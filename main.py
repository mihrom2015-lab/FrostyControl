"""Application entry point."""

from __future__ import annotations

import ctypes
import sys
import os
from pathlib import Path

from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtWidgets import QApplication, QMessageBox

from dashboard import MainWindow


def main() -> int:
    if sys.platform == "win32":
        try:
            shell32 = ctypes.windll.shell32
            shell32.SetCurrentProcessExplicitAppUserModelID.argtypes = [ctypes.c_wchar_p]
            shell32.SetCurrentProcessExplicitAppUserModelID.restype = ctypes.c_long
            shell32.SetCurrentProcessExplicitAppUserModelID("FrostyControl.IpponNA1050")
        except (AttributeError, OSError):
            pass
    QApplication.setOrganizationName("FrostyControl")
    QApplication.setApplicationName("IpponNA1050")
    app = QApplication(sys.argv)
    app.setApplicationDisplayName("Frosty Control")
    icon_path = Path(__file__).with_name("frosty.ico")
    if icon_path.exists():
        from PySide6.QtGui import QIcon

        app.setWindowIcon(QIcon(str(icon_path)))
    fonts_dir = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
    for font_file in ("segoeui.ttf", "segoeuib.ttf"):
        path = fonts_dir / font_file
        if path.exists():
            QFontDatabase.addApplicationFont(str(path))
    app.setFont(QFont("Segoe UI", 10))
    try:
        window = MainWindow()
    except Exception as exc:
        QMessageBox.critical(None, "Не удалось запустить программу", str(exc))
        return 1
    window.show()
    return app.exec()


if __name__ == "__main__":
    if "--perform" in sys.argv[1:]:
        from usb_recovery import cycle_ups_usb_port

        ok, message = cycle_ups_usb_port()
        print(message)
        raise SystemExit(0 if ok else 1)
    raise SystemExit(main())
