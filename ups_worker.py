"""Single-owner background HID worker; the GUI never blocks on USB reads."""

from __future__ import annotations

from datetime import datetime
from queue import Empty, Queue
import threading
import time

import hid
from PySide6.QtCore import QThread, Signal

from ups_core import DEFAULT_POLL_INTERVAL, PID, VID, Telemetry, build_command_payload, parse_q1
from usb_recovery import cycle_ups_usb_port


class UpsWorker(QThread):
    telemetry_received = Signal(object)
    connection_changed = Signal(str, str)
    event_logged = Signal(str)
    metrics_changed = Signal(dict)
    command_finished = Signal(str, bool, str)

    def __init__(self, poll_interval: float = DEFAULT_POLL_INTERVAL, auto_usb_recovery: bool = True):
        super().__init__()
        self.poll_interval = max(2.5, float(poll_interval))
        self.auto_usb_recovery = bool(auto_usb_recovery)
        self._stop_event = threading.Event()
        self._commands: Queue[tuple[str, bytes]] = Queue()
        self._device = None
        self._state = "stopped"
        self._consecutive_failures = 0
        self._reconnect_count = 0
        self._usb_reset_count = 0
        self._last_packet = "—"
        self._last_reset_at = 0.0
        self._auto_reset_paused = False

    def request_stop(self) -> None:
        self._stop_event.set()

    def set_auto_usb_recovery(self, enabled: bool) -> None:
        self.auto_usb_recovery = bool(enabled)
        if enabled:
            self._auto_reset_paused = False

    def set_poll_interval(self, seconds: float) -> None:
        self.poll_interval = max(2.5, min(30.0, float(seconds)))

    def send_command(self, command: str) -> None:
        try:
            payload = build_command_payload(command)
        except ValueError as exc:
            self.command_finished.emit(command, False, str(exc))
            return
        self._commands.put((command.strip().upper(), payload))

    def request_usb_reset(self) -> None:
        self._commands.put(("__USB_RESET__", b""))

    def _set_state(self, state: str, message: str) -> None:
        if state != self._state or state in {"recovering", "error"}:
            self._state = state
            self.connection_changed.emit(state, message)

    def _metrics(self) -> None:
        self.metrics_changed.emit(
            {
                "consecutive_failures": self._consecutive_failures,
                "reconnects": self._reconnect_count,
                "usb_resets": self._usb_reset_count,
                "last_packet": self._last_packet,
            }
        )

    def _close_device(self) -> None:
        device, self._device = self._device, None
        if device is not None:
            try:
                device.close()
            except Exception:
                pass

    def _open_device(self) -> bool:
        try:
            device = hid.device()
            device.open(VID, PID)
            self._device = device
            self._reconnect_count += 1
            self._set_state("connected", "USB HID подключён, ожидаю телеметрию.")
            self.event_logged.emit("Открыто соединение с USB HID 0665:5161.")
            self._metrics()
            self._stop_event.wait(0.2)
            return not self._stop_event.is_set()
        except Exception as exc:
            self._close_device()
            self._set_state("disconnected", f"ИБП не найден или HID занят: {exc}")
            return False

    def _read_q1(self) -> tuple[Telemetry | None, bytes]:
        assert self._device is not None
        self._device.write(b"\x00Q1\r\x00\x00\x00\x00")
        buffer = bytearray()
        deadline = time.monotonic() + 1.5
        while not self._stop_event.is_set() and time.monotonic() < deadline:
            chunk = self._device.read(64, timeout_ms=250)
            if chunk:
                buffer.extend(bytes(chunk))
                if len(buffer) > 512:
                    del buffer[:-512]
                if b"\r" in buffer:
                    return parse_q1(buffer), bytes(buffer)
        return parse_q1(buffer), bytes(buffer)

    def _handle_command(self, command: str, payload: bytes) -> None:
        if command == "__USB_RESET__":
            self._close_device()
            self._set_state("recovering", "Выполняю аппаратный сброс USB-порта.")
            self._last_reset_at = time.monotonic()
            try:
                ok, message = cycle_ups_usb_port()
            except Exception as exc:
                ok, message = False, f"Ошибка сброса USB-порта: {exc}"
            if ok:
                self._usb_reset_count += 1
                self._auto_reset_paused = False
            self.event_logged.emit(message)
            self._set_state("recovering" if ok else "disconnected", message)
            self._metrics()
            return
        if self._device is None:
            self.command_finished.emit(command, False, "ИБП не подключён.")
            return
        try:
            written = self._device.write(payload)
            if not written:
                self.command_finished.emit(command, False, "USB HID не принял команду.")
                return
            self.command_finished.emit(command, True, f"Команда {command} отправлена.")
            self.event_logged.emit(f"Отправлена команда ИБП: {command}.")
        except Exception as exc:
            self.command_finished.emit(command, False, f"Не удалось отправить команду: {exc}")
            self._set_state("degraded", "Ошибка отправки команды; восстанавливаю соединение.")
            self._close_device()

    def _handle_missed_packet(self, raw: bytes, exc: Exception | None = None) -> None:
        self._consecutive_failures += 1
        detail = f"Нет корректного Q1-ответа ({self._consecutive_failures}/3)."
        if raw:
            preview = raw.replace(b"\x00", b"").decode("ascii", errors="replace")[:90]
            detail += f" Принято: {preview!r}"
        if exc:
            detail += f" Ошибка: {exc}"
        self._set_state("degraded", detail)
        self.event_logged.emit(detail)
        self._metrics()

        if self._consecutive_failures < 3:
            return

        self._close_device()
        self._set_state("recovering", "Три сбоя подряд: переподключаю HID.")
        if self.auto_usb_recovery and not self._auto_reset_paused and time.monotonic() - self._last_reset_at >= 60.0:
            self._last_reset_at = time.monotonic()
            ok, message = cycle_ups_usb_port()
            if ok:
                self._usb_reset_count += 1
            elif "отменён" in message.lower() or "запросить права" in message.lower():
                self._auto_reset_paused = True
                message += " Автоматические запросы приостановлены до повторного включения или перезапуска программы."
            self.event_logged.emit(message)
            self._set_state("recovering", message)
        else:
            reason = "запрос прав отклонён ранее" if self._auto_reset_paused else "сброс USB отключён или действует пауза"
            self.event_logged.emit(f"Аппаратное восстановление пропущено: {reason}; выполняю обычное переподключение HID.")
        self._consecutive_failures = 0
        self._metrics()

    def _poll(self) -> None:
        if self._device is None and not self._open_device():
            return
        try:
            data, raw = self._read_q1()
            if data is None:
                self._handle_missed_packet(raw)
                return
            self._consecutive_failures = 0
            self._last_packet = datetime.now().strftime("%H:%M:%S")
            self._set_state("connected", "Телеметрия обновляется.")
            self.telemetry_received.emit(data)
            self._metrics()
        except Exception as exc:
            self._handle_missed_packet(b"", exc)

    def run(self) -> None:
        self._set_state("connecting", "Ищу ИБП 0665:5161.")
        next_poll = 0.0
        try:
            while not self._stop_event.is_set():
                now = time.monotonic()
                if now >= next_poll:
                    self._poll()
                    next_poll = time.monotonic() + self.poll_interval
                    continue
                try:
                    command, payload = self._commands.get(timeout=min(0.25, next_poll - now))
                except Empty:
                    continue
                self._handle_command(command, payload)
        finally:
            self._close_device()
            self._set_state("stopped", "Мониторинг остановлен.")

