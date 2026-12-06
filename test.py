"""Read-only HID discovery helper. It sends no commands to the UPS."""

import hid

from ups_core import PID, VID


def main() -> int:
    devices = hid.enumerate(VID, PID)
    print(f"Найдено HID-интерфейсов ИБП: {len(devices)}")
    for index, device in enumerate(devices):
        print(
            f"[{index}] interface={device.get('interface_number')} "
            f"usage_page={device.get('usage_page')!r} usage={device.get('usage')!r} "
            f"product={device.get('product_string')!r}"
        )
    if not devices:
        print("Проверьте кабель, диспетчер устройств и драйвер HID. Команды не отправлялись.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
