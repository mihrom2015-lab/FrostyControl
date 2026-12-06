"""Protocol helpers and clearly marked estimates for the Ippon NA+ Frosty 1050."""

from __future__ import annotations

from dataclasses import dataclass
import re


VID = 0x0665
PID = 0x5161
DEFAULT_POLL_INTERVAL = 3.0
BATTERY_PACK_AH = 3.2
BATTERY_CHEMISTRY = "Натрий-ионные"
USER_CONFIRMED_SOC_CALIBRATION = ((20.0, 0), (29.9, 100))

_NUMBER = re.compile(r"^-?(?:\d+(?:\.\d+)?|\.\d+)$")
_SHUTDOWN_COMMAND = re.compile(
    r"^S(?:\d{1,3}(?:\.\d{1,2})?|\.\d{1,2})$", re.IGNORECASE
)


@dataclass(frozen=True, slots=True)
class Telemetry:
    vin: float
    vin_fault: float
    vout: float
    load_pct: int
    frequency_hz: float
    battery_v: float
    temperature_c: float | None
    bits: str
    on_ac: bool
    battery_low: bool
    avr_active: bool
    ups_failed: bool
    line_interactive: bool
    test_active: bool
    shutdown_active: bool
    beeper_on: bool


def parse_q1(raw_bytes: bytes | bytearray | list[int]) -> Telemetry | None:
    """Parse a Q1 response, ignoring stale bytes before its latest opening paren."""
    try:
        text = bytes(raw_bytes).replace(b"\x00", b"").decode("ascii", errors="strict")
    except (TypeError, ValueError, UnicodeDecodeError):
        return None

    if "(" not in text:
        return None
    body = text[text.rfind("(") + 1 :]
    if "\r" in body:
        body = body.split("\r", 1)[0]
    fields = body.split()
    if len(fields) != 8:
        return None

    vin, vin_fault, vout, load, frequency, battery_v, temperature, bits = fields
    if not all(_NUMBER.fullmatch(value) for value in (vin, vin_fault, vout, frequency, battery_v)):
        return None
    if not load.isdecimal() or len(bits) != 8 or any(bit not in "01" for bit in bits):
        return None

    load_pct = int(load)
    if not 0 <= load_pct <= 100:
        return None

    try:
        temp_value = None if temperature == "--.-" else float(temperature)
        return Telemetry(
            vin=float(vin),
            vin_fault=float(vin_fault),
            vout=float(vout),
            load_pct=load_pct,
            frequency_hz=float(frequency),
            battery_v=float(battery_v),
            temperature_c=temp_value,
            bits=bits,
            on_ac=bits[0] == "0",                 # b7
            battery_low=bits[1] == "1",           # b6
            avr_active=bits[2] == "1",             # b5
            ups_failed=bits[3] == "1",             # b4
            line_interactive=bits[4] == "1",       # b3
            test_active=bits[5] == "1",            # b2
            shutdown_active=bits[6] == "1",        # b1
            beeper_on=bits[7] == "1",              # b0
        )
    except ValueError:
        return None


def build_command_payload(command: str) -> bytes:
    """Build a fixed-size 8-byte HID report for a supported UPS command."""
    command = command.strip().upper()
    if command not in {"Q", "T", "TL", "CT", "C"} and not _SHUTDOWN_COMMAND.fullmatch(command):
        raise ValueError("Команда не входит в безопасный список поддерживаемых команд")
    encoded = (command + "\r").encode("ascii")
    if len(encoded) > 7:
        raise ValueError("Команда не помещается в HID-отчёт длиной 8 байт")
    return b"\x00" + encoded.ljust(7, b"\x00")


def estimate_battery_percent(
    voltage: float, calibrated_points: list[tuple[float, int]] | None
) -> int | None:
    """Interpolate a user-measured voltage/charge curve without chemistry defaults."""
    if not calibrated_points or len(calibrated_points) < 2:
        return None
    points = sorted((float(volts), int(percent)) for volts, percent in calibrated_points)
    if any(not 0 <= percent <= 100 for _volts, percent in points):
        return None
    if any(points[i][0] >= points[i + 1][0] for i in range(len(points) - 1)):
        return None
    if any(points[i][1] > points[i + 1][1] for i in range(len(points) - 1)):
        return None
    if voltage <= points[0][0]:
        return points[0][1]
    if voltage >= points[-1][0]:
        return points[-1][1]
    for (volts_a, pct_a), (volts_b, pct_b) in zip(points, points[1:]):
        if volts_a <= voltage <= volts_b:
            ratio = (voltage - volts_a) / (volts_b - volts_a)
            return round(pct_a + ratio * (pct_b - pct_a))
    return None


def estimate_runtime_minutes(
    load_pct: int, calibrated_points: list[tuple[int, int]] | None
) -> int | None:
    """Interpolate measured runtime points; never invent a chemistry-based curve."""
    if not calibrated_points or len(calibrated_points) < 2 or load_pct <= 0:
        return None
    points = sorted((int(load), int(minutes)) for load, minutes in calibrated_points)
    if any(load <= 0 or minutes <= 0 for load, minutes in points):
        return None
    if any(points[i][0] >= points[i + 1][0] or points[i][1] < points[i + 1][1] for i in range(len(points) - 1)):
        return None
    if load_pct < points[0][0] or load_pct > points[-1][0]:
        return None
    for (load_a, time_a), (load_b, time_b) in zip(points, points[1:]):
        if load_a <= load_pct <= load_b:
            if load_a == load_b:
                return time_a
            ratio = (load_pct - load_a) / (load_b - load_a)
            return round(time_a + ratio * (time_b - time_a))
    return points[0][1] if load_pct == points[0][0] else points[-1][1]
