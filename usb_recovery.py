"""Windows-only hardware reset of the USB hub port used by the UPS bridge."""

from __future__ import annotations

import ctypes
import re
import subprocess
import sys
import time
from ctypes import wintypes
from pathlib import Path


IOCTL_USB_HUB_CYCLE_PORT = 0x00220444
USB_HUB_INTERFACE_GUID = "{f18a0e88-c30c-11d0-8815-00a0c906bed8}"


class _CyclePortParams(ctypes.Structure):
    _fields_ = [("ConnectionIndex", wintypes.ULONG), ("StatusReturned", wintypes.ULONG)]


def _is_admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except (AttributeError, OSError):
        return False


def _request_elevated_reset() -> tuple[bool, str]:
    """Ask Windows for one UAC elevation when an automatic reset needs admin rights."""
    python = str(Path(sys.executable).resolve())
    if getattr(sys, "frozen", False):
        # A packaged build must relaunch itself; python -m usb_recovery is
        # unavailable once the application is frozen into a single exe.
        app_dir = str(Path(python).parent)
        arguments = ["--perform"]
    else:
        app_dir = str(Path(__file__).resolve().parent)
        arguments = ["-m", "usb_recovery", "--perform"]
    quote = lambda value: "'" + value.replace("'", "''") + "'"
    quoted_arguments = ",".join(quote(argument) for argument in arguments)
    script = (
        "$ErrorActionPreference='Stop'; "
        f"$p=Start-Process -FilePath {quote(python)} "
        f"-ArgumentList @({quoted_arguments}) "
        f"-WorkingDirectory {quote(app_dir)} -Verb RunAs -WindowStyle Hidden -Wait -PassThru; "
        "exit $p.ExitCode"
    )
    try:
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
            capture_output=True,
            text=True,
            timeout=50,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            check=False,
        )
    except subprocess.TimeoutExpired:
        return False, "Не дождался ответа от запроса прав администратора."
    except OSError as exc:
        return False, f"Не удалось запросить права администратора: {exc}"
    if result.returncode == 0:
        return True, "USB-порт перезапущен с правами администратора."
    return False, "Аппаратный сброс отменён или не выполнен. При необходимости запустите программу от администратора."


def _find_parent_hub() -> tuple[str, int] | None:
    script = r"""
$ErrorActionPreference = 'Stop'
$dev = Get-PnpDevice -PresentOnly | Where-Object {
    $_.InstanceId -like 'USB\VID_0665&PID_5161*'
} | Select-Object -First 1
if ($dev) {
    $parent = (Get-PnpDeviceProperty -InstanceId $dev.InstanceId -KeyName 'DEVPKEY_Device_Parent').Data
    $loc = (Get-PnpDeviceProperty -InstanceId $dev.InstanceId -KeyName 'DEVPKEY_Device_LocationInfo').Data
    Write-Output "$parent|$loc"
}
"""
    try:
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
            capture_output=True,
            text=True,
            timeout=10,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if result.returncode != 0:
        return None
    output = result.stdout.strip()
    if "|" not in output:
        return None
    parent_id, location = output.split("|", 1)
    match = re.search(r"Port_#(\d+)", location)
    if not match:
        return None
    return parent_id, int(match.group(1))


def cycle_ups_usb_port() -> tuple[bool, str]:
    """Power-cycle the UPS USB port; requires an elevated Windows process."""
    if __import__("sys").platform != "win32":
        return False, "Аппаратный сброс USB-порта доступен только в Windows."
    if not _is_admin():
        return _request_elevated_reset()

    hub = _find_parent_hub()
    if hub is None:
        return False, "Не удалось определить родительский USB-хаб и номер порта ИБП."
    parent_id, port_number = hub
    path = "\\\\?\\" + parent_id.replace("\\", "#") + f"#{USB_HUB_INTERFACE_GUID}"

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateFileW.restype = wintypes.HANDLE
    kernel32.CreateFileW.argtypes = [
        wintypes.LPCWSTR,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.LPVOID,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.HANDLE,
    ]
    kernel32.DeviceIoControl.restype = wintypes.BOOL
    kernel32.DeviceIoControl.argtypes = [
        wintypes.HANDLE,
        wintypes.DWORD,
        wintypes.LPVOID,
        wintypes.DWORD,
        wintypes.LPVOID,
        wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD),
        wintypes.LPVOID,
    ]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL

    handle = kernel32.CreateFileW(
        path,
        0x40000000,  # GENERIC_WRITE
        0x00000001 | 0x00000002,
        None,
        3,  # OPEN_EXISTING
        0,
        None,
    )
    invalid_handle = ctypes.c_void_p(-1).value
    if handle in (None, invalid_handle):
        code = ctypes.get_last_error()
        return False, f"Не удалось открыть USB-хаб (код Windows {code})."

    try:
        params = _CyclePortParams(ConnectionIndex=port_number, StatusReturned=0)
        returned = wintypes.DWORD(0)
        success = kernel32.DeviceIoControl(
            handle,
            IOCTL_USB_HUB_CYCLE_PORT,
            ctypes.byref(params),
            ctypes.sizeof(params),
            ctypes.byref(params),
            ctypes.sizeof(params),
            ctypes.byref(returned),
            None,
        )
        if not success:
            code = ctypes.get_last_error()
            return False, f"USB-хаб отказал в перезапуске порта (код Windows {code})."
        time.sleep(2.0)
        return True, f"USB-порт ИБП #{port_number} перезапущен."
    finally:
        kernel32.CloseHandle(handle)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--perform":
        ok, message = cycle_ups_usb_port()
        print(message)
        raise SystemExit(0 if ok else 1)
