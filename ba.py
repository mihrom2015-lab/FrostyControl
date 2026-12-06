"""Safe replacement for the old ASCII command sweep.

The old sweep included the Q command, which toggles the UPS beeper. This helper
now performs read-only HID discovery and never probes control commands.
"""

from test import main


if __name__ == "__main__":
    print("Перебор команд отключён: некоторые команды управляют ИБП.")
    raise SystemExit(main())
