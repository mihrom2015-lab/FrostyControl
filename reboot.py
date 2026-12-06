"""Manual command-line hardware cycle of the UPS USB port."""

from usb_recovery import cycle_ups_usb_port


if __name__ == "__main__":
    ok, message = cycle_ups_usb_port()
    print(message)
    raise SystemExit(0 if ok else 1)
