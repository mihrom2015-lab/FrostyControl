# Frosty Control
[English](README.md) | [Русский](README.ru.md)


Frosty Control is a Windows desktop app for monitoring and controlling an Ippon NA+ Frosty 1050 UPS over USB HID.

It is built for this UPS and its USB interface (VID 0665, PID 5161). Other models have not been verified.

## Downloads

- **Portable:** download FrostyControl-Portable.zip, extract it, and run FrostyControl.exe.
- **Installer:** download FrostyControl-Setup.zip, extract it, and run FrostyControl-Setup.exe.

Neither package needs Python installed on the computer.

## What it does

- Shows input and output voltage, load, battery voltage, line frequency, and UPS status.
- Offers confirmed controls for the beeper, battery tests, outlet timers, and USB reconnection.
- Can export the current session’s telemetry to CSV. Charts and logs are kept in memory while the app is open.
- Saves app preferences between runs.

Windows uses its built-in HID driver. Do not replace it with WinUSB or a Zadig driver. Close other UPS tools before starting Frosty Control; only one program should use the USB interface at a time.

## Safety and estimates

UPS control commands do not return confirmation from the device. A “sent” status does not prove that the UPS carried out the command.

Windows shutdown automation is off by default. If you enable it, review its voltage threshold and delay first. The initial threshold is based on one owner’s observations, not a calibrated battery specification. Charge and runtime estimates are also off until you enable and calibrate them.

USB recovery restarts the UPS’s USB connection. It does not switch off the UPS outlets. Windows may ask for administrator approval to cycle the USB port.

## Run from source

Python 3.10 or newer is needed:

    python -m pip install -r requirements.txt
    python main.py

## Build release packages

Install the build dependencies and Inno Setup 6, then run release.ps1 in PowerShell:

    python -m pip install -r requirements-build.txt
    .\release.ps1

The script writes FrostyControl-Portable.zip and FrostyControl-Setup.zip to dist/. The portable archive contains the standalone app; the setup archive contains the Windows installer. Inno Setup is available from jrsoftware.org.

The hardware and protocol notes are in read.md (Russian).

## License

Released under the [MIT License](LICENSE).