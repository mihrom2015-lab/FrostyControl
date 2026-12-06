"""Opt-in power automations. Every automatic action is disabled by default."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, time as datetime_time

from ups_core import Telemetry


@dataclass(slots=True)
class AutomationSettings:
    night_mute_enabled: bool = False
    night_start: str = "23:00"
    night_end: str = "07:00"
    shutdown_enabled: bool = False
    shutdown_voltage_v: float = 20.0
    shutdown_hold_seconds: int = 20


@dataclass(frozen=True, slots=True)
class AutomationAction:
    kind: str
    message: str


def _parse_clock(value: str, fallback: datetime_time) -> datetime_time:
    try:
        hour, minute = (int(part) for part in value.split(":", 1))
        if 0 <= hour <= 23 and 0 <= minute <= 59:
            return datetime_time(hour, minute)
    except (AttributeError, TypeError, ValueError):
        pass
    return fallback


def _in_time_window(now: datetime, start_text: str, end_text: str) -> bool:
    start = _parse_clock(start_text, datetime_time(23, 0))
    end = _parse_clock(end_text, datetime_time(7, 0))
    current = now.time().replace(second=0, microsecond=0)
    if start == end:
        return True
    if start < end:
        return start <= current < end
    return current >= start or current < end


class AutomationController:
    """Turns fresh telemetry into opt-in, one-shot actions for the UI to execute."""

    def __init__(self, settings: AutomationSettings | None = None) -> None:
        self.settings = settings or AutomationSettings()
        self._previous_on_ac: bool | None = None
        self._low_since: datetime | None = None
        self._last_sample_at: datetime | None = None
        self._shutdown_scheduled = False

    @property
    def shutdown_scheduled(self) -> bool:
        return self._shutdown_scheduled

    def observe(self, data: Telemetry, now: datetime | None = None) -> list[AutomationAction]:
        now = now or datetime.now()
        actions: list[AutomationAction] = []

        if self._last_sample_at and (now - self._last_sample_at).total_seconds() > 9:
            # A long telemetry gap must not count as proof that the UPS stayed low.
            self._low_since = None

        entered_battery = self._previous_on_ac is True and not data.on_ac
        if (
            entered_battery
            and self.settings.night_mute_enabled
            and data.beeper_on
            and _in_time_window(now, self.settings.night_start, self.settings.night_end)
        ):
            actions.append(AutomationAction("mute_beeper", "Ночной режим: отключаю пищалку."))

        if data.on_ac:
            self._low_since = None
            if self._shutdown_scheduled:
                self._shutdown_scheduled = False
                actions.append(
                    AutomationAction(
                        "cancel_shutdown",
                        "Сеть восстановилась: отменяю таймер отключения розеток и Windows.",
                    )
                )
        elif self.settings.shutdown_enabled:
            if data.battery_v <= self.settings.shutdown_voltage_v:
                if self._low_since is None:
                    self._low_since = now
                elapsed = (now - self._low_since).total_seconds()
                if elapsed >= max(0, self.settings.shutdown_hold_seconds) and not self._shutdown_scheduled:
                    self._shutdown_scheduled = True
                    actions.append(
                        AutomationAction(
                            "schedule_shutdown",
                            "Напряжение АКБ ниже порога: планирую отключение ИБП и Windows.",
                        )
                    )
            else:
                self._low_since = None
        else:
            self._low_since = None

        self._previous_on_ac = data.on_ac
        self._last_sample_at = now
        return actions

    def disconnected(self) -> None:
        """Forget any not-yet-confirmed low-voltage interval after a link loss."""
        self._low_since = None
