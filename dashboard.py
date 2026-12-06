"""Polished Windows desktop dashboard for the Ippon NA+ Frosty 1050."""

from __future__ import annotations

import csv
from collections import deque
from datetime import datetime, timedelta
import json
from pathlib import Path
import subprocess
import sys

from PySide6.QtCore import QSettings, QSize, Qt, QTime, QTimer
from PySide6.QtGui import QAction, QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QStackedWidget,
    QSystemTrayIcon,
    QTimeEdit,
    QVBoxLayout,
    QWidget,
)

from automation import AutomationAction, AutomationController, AutomationSettings
from ups_core import (
    BATTERY_CHEMISTRY,
    BATTERY_PACK_AH,
    USER_CONFIRMED_SOC_CALIBRATION,
    Telemetry,
    estimate_battery_percent,
    estimate_runtime_minutes,
)
from ups_worker import UpsWorker


APP_STYLE = """
QWidget { color: #e6edf2; font-family: 'Segoe UI'; font-size: 10pt; }
QMainWindow, QWidget#root { background: #0b1117; }
QScrollArea::viewport { background: #0b1117; }
QWidget#pageSurface { background: #0b1117; }
QFrame#sidebar { background: #0e171f; border-right: 1px solid #1d2a34; }
QFrame#topbar { background: #0b1117; border-bottom: 1px solid #1d2a34; }
QFrame#panel, QFrame#metricCard { background: #111b24; border: 1px solid #22323e; border-radius: 13px; }
QFrame#metricCard:hover, QFrame#panel:hover { border-color: #304654; }
QLabel#muted { color: #8b9ba8; }
QLabel#eyebrow { color: #7e929f; font-size: 9pt; font-weight: 600; }
QLabel#pageTitle { color: #f1f5f7; font-size: 21pt; font-weight: 650; }
QLabel#metricValue { color: #f3f7f9; font-size: 24pt; font-weight: 650; }
QLabel#metricUnit { color: #a1b1bb; font-size: 10pt; }
QLabel#metricCaption { color: #94a5b0; font-size: 9pt; }
QLabel#sectionTitle { color: #e5edf1; font-size: 12pt; font-weight: 600; }
QLabel#statusPill { background: #13271f; color: #87e0b2; border: 1px solid #28533e; border-radius: 11px; padding: 7px 12px; font-weight: 600; }
QLabel#statusPill[status='warning'] { background: #30271a; color: #f0c477; border-color: #69502a; }
QLabel#statusPill[status='error'] { background: #321f20; color: #f19c9c; border-color: #653234; }
QFrame#alertBanner { background: #30271a; border: 1px solid #69502a; border-radius: 10px; }
QFrame#alertBanner[status='error'] { background: #321f20; border-color: #653234; }
QFrame#alertBanner[status='info'] { background: #172730; border-color: #2d4c5b; }
QLabel#alertText { color: #f0c477; font-weight: 600; }
QFrame#alertBanner[status='error'] QLabel#alertText { color: #f19c9c; }
QFrame#alertBanner[status='info'] QLabel#alertText { color: #9bc8de; }
QLabel#statusField { color: #cbd7dd; font-weight: 550; }
QLabel#statusField[status='good'] { color: #87e0b2; }
QLabel#statusField[status='warning'] { color: #f0c477; }
QLabel#statusField[status='error'] { color: #f19c9c; }
QPushButton { background: #17232c; border: 1px solid #2a3a46; border-radius: 8px; padding: 9px 13px; color: #e2e9ed; }
QPushButton:hover { background: #20313c; border-color: #456271; }
QPushButton:pressed { background: #132029; }
QPushButton:disabled { color: #65737c; background: #111920; border-color: #202a31; }
QPushButton#primaryButton { background: #1e6453; border-color: #2f8e75; color: #f1fffa; font-weight: 600; }
QPushButton#primaryButton:hover { background: #267b66; }
QPushButton#dangerButton { background: #3a2425; border-color: #694044; color: #f2b4b2; }
QPushButton#navButton { text-align: left; padding: 11px 13px; background: transparent; border: 1px solid transparent; color: #9aabb5; }
QPushButton#navButton:hover { color: #e9f0f3; background: #15222b; }
QPushButton#navButton[active='true'] { background: #172b32; border-color: #254e4d; color: #8fe0c2; }
QComboBox, QSpinBox, QDoubleSpinBox, QTimeEdit { background: #0e171f; border: 1px solid #2a3a46; border-radius: 7px; padding: 7px 9px; min-height: 20px; }
QComboBox:hover, QSpinBox:hover, QDoubleSpinBox:hover, QTimeEdit:hover { border-color: #42616d; }
QComboBox QAbstractItemView { background: #111b24; border: 1px solid #2a3a46; selection-background-color: #21443f; }
QCheckBox { spacing: 9px; color: #dce5e9; }
QCheckBox::indicator { width: 17px; height: 17px; border: 1px solid #43535e; border-radius: 5px; background: #101820; }
QCheckBox::indicator:checked { background: #3aa889; border-color: #62d3b1; }
QScrollArea { border: none; background: transparent; }
QFrame#chart { background: #0e171f; border: 1px solid #22323e; border-radius: 11px; }
QFrame#eventRow { background: transparent; border: none; border-bottom: 1px solid #202d36; }
QMenu { background: #111b24; border: 1px solid #2a3a46; padding: 5px; }
QMenu::item { padding: 7px 24px; border-radius: 5px; }
QMenu::item:selected { background: #21443f; }
QToolTip { color: #e6edf2; background: #101820; border: 1px solid #30414d; padding: 5px; }
"""


def _panel() -> QFrame:
    frame = QFrame()
    frame.setObjectName("panel")
    return frame


class MetricCard(QFrame):
    def __init__(self, title: str, unit: str) -> None:
        super().__init__()
        self.setObjectName("metricCard")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(3)
        self.title = QLabel(title)
        self.title.setObjectName("metricCaption")
        row = QHBoxLayout()
        row.setSpacing(6)
        self.value = QLabel("—")
        self.value.setObjectName("metricValue")
        self.unit = QLabel(unit)
        self.unit.setObjectName("metricUnit")
        self.unit.setAlignment(Qt.AlignmentFlag.AlignBottom)
        row.addWidget(self.value)
        row.addWidget(self.unit)
        row.addStretch(1)
        layout.addWidget(self.title)
        layout.addLayout(row)

    def set_value(self, value: str) -> None:
        self.value.setText(value)


class MiniChart(QFrame):
    def __init__(self, title: str, fields: list[tuple[str, str, QColor]], low: float, high: float) -> None:
        super().__init__()
        self.setObjectName("chart")
        self.title = title
        self.fields = fields
        self.low = low
        self.high = high
        self.samples: list[tuple[datetime, Telemetry]] = []
        self.seconds = 900
        self.setMinimumHeight(176)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def set_data(self, samples: list[tuple[datetime, Telemetry]], seconds: int) -> None:
        self.samples = samples
        self.seconds = seconds
        self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), QColor("#0e171f"))
        painter.setPen(QColor("#dce6eb"))
        painter.setFont(self.font())
        painter.drawText(14, 24, self.title)

        legend_x = 14
        for label, _field, color in self.fields:
            painter.setPen(QPen(color, 2.5))
            painter.drawLine(legend_x, 42, legend_x + 13, 42)
            painter.setPen(QColor("#94a5b0"))
            painter.drawText(legend_x + 18, 46, label)
            legend_x += painter.fontMetrics().horizontalAdvance(label) + 36

        left, right, top, bottom = 42, self.width() - 14, 57, self.height() - 26
        chart_w, chart_h = max(1, right - left), max(1, bottom - top)
        painter.setPen(QPen(QColor("#25343e"), 1, Qt.PenStyle.DashLine))
        for i in range(4):
            y = top + chart_h * i / 3
            painter.drawLine(left, round(y), right, round(y))
        painter.setPen(QColor("#71838e"))
        painter.setFont(self.font())
        painter.drawText(6, top + 4, f"{self.high:g}")
        painter.drawText(6, bottom, f"{self.low:g}")

        cutoff = datetime.now() - timedelta(seconds=self.seconds)
        visible = [(stamp, sample) for stamp, sample in self.samples if stamp >= cutoff]
        if not visible:
            painter.setPen(QColor("#71838e"))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "Жду первые показания")
            return

        span = max(1.0, float(self.seconds))
        now_timestamp = datetime.now().timestamp()
        for _label, field, color in self.fields:
            path = QPainterPath()
            started = False
            for stamp, sample in visible:
                value = float(getattr(sample, field))
                x = right - ((now_timestamp - stamp.timestamp()) / span) * chart_w
                x = max(left, min(right, x))
                ratio = (value - self.low) / (self.high - self.low)
                y = bottom - max(0.0, min(1.0, ratio)) * chart_h
                if not started:
                    path.moveTo(x, y)
                    started = True
                else:
                    path.lineTo(x, y)
            painter.setPen(QPen(color, 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            painter.drawPath(path)


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Frosty Control · Ippon NA+ 1050")
        self._last_vin: float | None = None
        self._last_vin_at: datetime | None = None
        self._last_jump_at: datetime | None = None
        self._jump_alert_until: datetime | None = None
        self._jump_alert_text = ""
        self._alert_states: dict[str, str] = {}
        self._notification_sent_at: dict[str, datetime] = {}
        self.setStyleSheet(APP_STYLE)
        self.settings = QSettings("FrostyControl", "IpponNA1050")
        self.worker = UpsWorker(
            poll_interval=self._setting_float("poll_interval", 3.0),
            auto_usb_recovery=self._setting_bool("auto_usb_recovery", True),
        )
        self.samples: deque[tuple[datetime, Telemetry]] = deque(maxlen=14400)
        self.current_data: Telemetry | None = None
        self.current_status = "connecting"
        self.shutdown_process_active = False
        self._runtime_battery_started_at: datetime | None = None
        self._runtime_battery_start_seconds: float | None = None
        self._tray_message_shown = False
        self._automation_settings = self._load_automation_settings()
        self.automation = AutomationController(self._automation_settings)
        self._build_window()
        self._build_pages()
        self._connect_worker()
        self._setup_tray()
        self.worker.start()
        self.chart_timer = QTimer(self)
        self.chart_timer.timeout.connect(self._refresh_charts)
        self.chart_timer.start(1500)

    def _setting_bool(self, key: str, default: bool) -> bool:
        return self.settings.value(key, default, type=bool)

    def _setting_float(self, key: str, default: float) -> float:
        try:
            return float(self.settings.value(key, default))
        except (TypeError, ValueError):
            return default

    def _load_automation_settings(self) -> AutomationSettings:
        shutdown_voltage = self._setting_float("shutdown_voltage", 20.0)
        if shutdown_voltage <= 0:
            shutdown_voltage = 20.0
        return AutomationSettings(
            night_mute_enabled=self._setting_bool("auto_night_mute", False),
            night_start=str(self.settings.value("night_start", "23:00")),
            night_end=str(self.settings.value("night_end", "07:00")),
            shutdown_enabled=self._setting_bool("auto_shutdown", False),
            shutdown_voltage_v=shutdown_voltage,
            shutdown_hold_seconds=int(self.settings.value("shutdown_hold", 20)),
        )

    def _build_window(self) -> None:
        screen = self.screen() or QApplication.primaryScreen()
        if screen is not None:
            available = screen.availableGeometry()
            width = max(min(960, available.width()), min(1320, round(available.width() * 0.88)))
            height = max(min(640, available.height()), min(860, round(available.height() * 0.88)))
            self.setMinimumSize(min(1120, width), min(720, height))
            self.resize(width, height)
            self.move(available.center() - self.rect().center())
        else:
            self.setMinimumSize(1120, 720)
            self.resize(1320, 860)

        root = QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)
        shell = QHBoxLayout(root)
        shell.setContentsMargins(0, 0, 0, 0)
        shell.setSpacing(0)

        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(218)
        side = QVBoxLayout(sidebar)
        side.setContentsMargins(15, 20, 15, 16)
        side.setSpacing(8)
        brand = QHBoxLayout()
        brand_dot = QLabel("●")
        brand_dot.setStyleSheet("color:#68d8b4;font-size:21pt;")
        brand_name = QLabel("FROSTY\nCONTROL")
        brand_name.setStyleSheet("font-size:10pt;font-weight:700;letter-spacing:1px;color:#e7f0f3;")
        brand.addWidget(brand_dot)
        brand.addWidget(brand_name)
        brand.addStretch(1)
        side.addLayout(brand)
        side.addSpacing(24)
        side_label = QLabel("УПРАВЛЕНИЕ")
        side_label.setObjectName("eyebrow")
        side.addWidget(side_label)

        self.nav_buttons: list[QPushButton] = []
        self.page_stack = QStackedWidget()
        for title in ("Обзор", "Команды ИБП", "Автоматика", "Настройки", "События"):
            button = QPushButton(title)
            button.setObjectName("navButton")
            button.setProperty("active", "false")
            button.clicked.connect(lambda _checked=False, i=len(self.nav_buttons): self._select_page(i))
            self.nav_buttons.append(button)
            side.addWidget(button)

        side.addStretch(1)
        device_footer = QLabel("IPPON  ·  NA+ FROSTY 1050\n24 В  ·  USB HID")
        device_footer.setObjectName("muted")
        device_footer.setStyleSheet("font-size:8pt;line-height:1.4;")
        side.addWidget(device_footer)
        shell.addWidget(sidebar)

        content = QWidget()
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(28, 0, 28, 20)
        content_layout.setSpacing(16)
        topbar = QFrame()
        topbar.setObjectName("topbar")
        topbar.setFixedHeight(78)
        top_layout = QHBoxLayout(topbar)
        top_layout.setContentsMargins(0, 0, 0, 0)
        self.header_title = QLabel("Обзор")
        self.header_title.setObjectName("pageTitle")
        self.connection_pill = QLabel("Поиск ИБП")
        self.connection_pill.setObjectName("statusPill")
        self.connection_pill.setProperty("status", "warning")
        self.clock_label = QLabel("—")
        self.clock_label.setObjectName("muted")
        top_layout.addWidget(self.header_title)
        top_layout.addStretch(1)
        top_layout.addWidget(self.clock_label)
        top_layout.addSpacing(16)
        top_layout.addWidget(self.connection_pill)
        content_layout.addWidget(topbar)
        content_layout.addWidget(self.page_stack, 1)
        shell.addWidget(content, 1)
        self._select_page(0)

        self.clock_timer = QTimer(self)
        self.clock_timer.timeout.connect(lambda: self.clock_label.setText(datetime.now().strftime("%d.%m.%Y  %H:%M:%S")))
        self.clock_timer.start(1000)

    def _page_container(self) -> tuple[QWidget, QVBoxLayout]:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 7, 0, 0)
        layout.setSpacing(15)
        return page, layout

    def _page_heading(self, title: str, subtitle: str) -> QWidget:
        block = QWidget()
        layout = QVBoxLayout(block)
        layout.setContentsMargins(0, 0, 0, 4)
        layout.setSpacing(3)
        title_label = QLabel(title)
        title_label.setObjectName("sectionTitle")
        subtitle_label = QLabel(subtitle)
        subtitle_label.setObjectName("muted")
        subtitle_label.setWordWrap(True)
        layout.addWidget(title_label)
        layout.addWidget(subtitle_label)
        return block

    def _build_pages(self) -> None:
        self.overview_page = self._build_overview_page()
        self.controls_page = self._build_controls_page()
        self.automation_page = self._build_automation_page()
        self.settings_page = self._build_settings_page()
        self.events_page = self._build_events_page()
        for page in (self.overview_page, self.controls_page, self.automation_page, self.settings_page, self.events_page):
            page.setObjectName("pageSurface")
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setWidget(page)
            self.page_stack.addWidget(scroll)

    def _build_overview_page(self) -> QWidget:
        page, layout = self._page_container()
        cards_grid = QGridLayout()
        cards_grid.setHorizontalSpacing(12)
        cards_grid.setVerticalSpacing(12)
        self.cards = {
            "vin": MetricCard("ВХОДНОЕ НАПРЯЖЕНИЕ", "В"),
            "vout": MetricCard("ВЫХОДНОЕ НАПРЯЖЕНИЕ", "В"),
            "load": MetricCard("НАГРУЗКА", "%"),
            "watts": MetricCard("ОЦЕНКА МОЩНОСТИ", "Вт"),
            "battery": MetricCard("АККУМУЛЯТОРЫ", "В"),
            "charge": MetricCard("ЗАРЯД", "%"),
            "runtime": MetricCard("АВТОНОМНОСТЬ", ""),
            "frequency": MetricCard("ЧАСТОТА СЕТИ", "Гц"),
        }
        for i, card in enumerate(self.cards.values()):
            cards_grid.addWidget(card, i // 4, i % 4)
        layout.addLayout(cards_grid)

        charts_panel = _panel()
        charts_layout = QVBoxLayout(charts_panel)
        charts_layout.setContentsMargins(14, 13, 14, 14)
        chart_header = QHBoxLayout()
        chart_title = QLabel("Графики")
        chart_title.setObjectName("sectionTitle")
        self.range_combo = QComboBox()
        for label, seconds in (("15 минут", 900), ("1 час", 3600), ("6 часов", 21600), ("12 часов", 43200)):
            self.range_combo.addItem(label, seconds)
        self.range_combo.setCurrentIndex(0)
        self.range_combo.currentIndexChanged.connect(self._refresh_charts)
        chart_header.addWidget(chart_title)
        chart_header.addStretch(1)
        chart_header.addWidget(QLabel("Период"))
        chart_header.addWidget(self.range_combo)
        charts_layout.addLayout(chart_header)
        chart_row = QHBoxLayout()
        chart_row.setSpacing(10)
        self.chart_voltage = MiniChart("Напряжение", [("Вход", "vin", QColor("#59c9ae")), ("Выход", "vout", QColor("#7caee8"))], 180, 270)
        self.chart_load = MiniChart("Нагрузка", [("Нагрузка", "load_pct", QColor("#e4b768"))], 0, 100)
        self.chart_battery = MiniChart("Батарейный блок", [("АКБ", "battery_v", QColor("#cb9be9"))], 0, 35)
        chart_row.addWidget(self.chart_voltage, 3)
        chart_row.addWidget(self.chart_load, 2)
        chart_row.addWidget(self.chart_battery, 2)
        charts_layout.addLayout(chart_row)
        layout.addWidget(charts_panel, 1)

        self.alert_banner = QFrame()
        self.alert_banner.setObjectName("alertBanner")
        alert_layout = QHBoxLayout(self.alert_banner)
        alert_layout.setContentsMargins(14, 10, 14, 10)
        self.alert_text = QLabel()
        self.alert_text.setObjectName("alertText")
        self.alert_text.setWordWrap(True)
        alert_layout.addWidget(self.alert_text, 1)
        self.alert_banner.hide()
        layout.addWidget(self.alert_banner)

        info = _panel()
        info_layout = QGridLayout(info)
        info_layout.setContentsMargins(15, 11, 15, 11)
        info_layout.setHorizontalSpacing(22)
        info_layout.setVerticalSpacing(8)
        info_layout.setColumnStretch(0, 1)
        info_layout.setColumnStretch(1, 1)
        self.line_status = QLabel("Сеть: ожидание данных")
        self.power_status = QLabel("Питание: —")
        self.avr_status = QLabel("AVR: —")
        self.topology_status = QLabel("Топология: —")
        for field in (self.line_status, self.power_status, self.avr_status, self.topology_status):
            field.setObjectName("statusField")
            field.setWordWrap(True)
        info_layout.addWidget(self.line_status, 0, 0)
        info_layout.addWidget(self.power_status, 0, 1)
        info_layout.addWidget(self.avr_status, 1, 0)
        info_layout.addWidget(self.topology_status, 1, 1)
        layout.addWidget(info)

        health = _panel()
        health_layout = QHBoxLayout(health)
        health_layout.setContentsMargins(15, 10, 15, 10)
        health_title = QLabel("СВЯЗЬ")
        health_title.setObjectName("eyebrow")
        self.health_summary = QLabel("Ожидание статистики первого опроса")
        self.health_summary.setObjectName("muted")
        health_layout.addWidget(health_title)
        health_layout.addSpacing(12)
        health_layout.addWidget(self.health_summary, 1)
        layout.addWidget(health)
        return page

    def _build_controls_page(self) -> QWidget:
        page, layout = self._page_container()
        layout.addWidget(self._page_heading("Команды ИБП", "Команды управления отправляются без ответа. Перед каждой опасной операцией программа покажет подтверждение."))

        panel = _panel()
        box = QVBoxLayout(panel)
        box.setContentsMargins(18, 16, 18, 18)
        box.setSpacing(12)
        box.addWidget(QLabel("Звуковой сигнал и тест аккумуляторов", objectName="sectionTitle"))
        row = QHBoxLayout()
        self.beeper_button = QPushButton("Переключить пищалку")
        self.test_button = QPushButton("Тест аккумулятора · 10 сек")
        self.deep_test_button = QPushButton("Глубокий тест")
        self.cancel_test_button = QPushButton("Остановить тест")
        for button in (self.beeper_button, self.test_button, self.deep_test_button, self.cancel_test_button):
            row.addWidget(button)
        box.addLayout(row)
        box.addWidget(QLabel("Таймер розеток ИБП", objectName="sectionTitle"))
        timer_row = QHBoxLayout()
        self.outlet_minutes = QSpinBox()
        self.outlet_minutes.setRange(1, 999)
        self.outlet_minutes.setValue(1)
        self.outlet_minutes.setSuffix(" мин")
        self.schedule_button = QPushButton("Выключить розетки по таймеру")
        self.cancel_timer_button = QPushButton("Отменить таймер ИБП")
        self.reset_usb_button = QPushButton("Перезапустить USB-порт")
        timer_row.addWidget(QLabel("Через"))
        timer_row.addWidget(self.outlet_minutes)
        timer_row.addWidget(self.schedule_button)
        timer_row.addWidget(self.cancel_timer_button)
        timer_row.addStretch(1)
        box.addLayout(timer_row)
        box.addWidget(self.reset_usb_button)
        help_text = QLabel(
            "Глубокий тест разряжает батареи. Таймер розеток может отключить подключённое оборудование. "
            "Аппаратный сброс USB только переподключает USB-мост; он не перезапускает ИБП. "
            "Сброс порта требует запуска программы от администратора."
        )
        help_text.setObjectName("muted")
        help_text.setWordWrap(True)
        box.addWidget(help_text)
        layout.addWidget(panel)
        layout.addStretch(1)

        self.beeper_button.clicked.connect(self._toggle_beeper)
        self.test_button.clicked.connect(lambda: self._confirm_and_send("T", "Запустить тест батареи на 10 секунд? ИБП временно перейдёт на аккумуляторы."))
        self.deep_test_button.clicked.connect(lambda: self._confirm_and_send("TL", "Глубокий тест разряжает батареи. Продолжать только при отключённой чувствительной нагрузке. Запустить тест?"))
        self.cancel_test_button.clicked.connect(lambda: self._confirm_and_send("CT", "Остановить текущий тест батареи?"))
        self.schedule_button.clicked.connect(self._schedule_outlets)
        self.cancel_timer_button.clicked.connect(lambda: self._confirm_and_send("C", "Отменить таймер отключения розеток ИБП?"))
        self.reset_usb_button.clicked.connect(self._manual_usb_reset)
        return page

    def _build_automation_page(self) -> QWidget:
        page, layout = self._page_container()
        layout.addWidget(self._page_heading("Автоматика", "Все действия отключены при первой установке. Включайте их только после проверки параметров аккумуляторов и поведения ИБП."))

        notice = _panel()
        notice_layout = QVBoxLayout(notice)
        notice_layout.setContentsMargins(16, 14, 16, 14)
        notice_title = QLabel("Натрий-ионные аккумуляторы · 24 В · 3,2 А·ч")
        notice_title.setObjectName("sectionTitle")
        notice_body = QLabel(
            "Пороговые напряжения и время автономности пока не откалиброваны. "
            "Пока измерения не проведены, заряд и остаток времени не рассчитываются, "
            "а автоматическое выключение оставьте выключенным."
        )
        notice_body.setObjectName("muted")
        notice_body.setWordWrap(True)
        notice_layout.addWidget(notice_title)
        notice_layout.addWidget(notice_body)
        layout.addWidget(notice)

        night_panel = _panel()
        night_layout = QVBoxLayout(night_panel)
        night_layout.setContentsMargins(17, 15, 17, 16)
        self.night_mute_check = QCheckBox("Глушить пищалку при переходе на батарею ночью")
        self.night_mute_check.setChecked(self._automation_settings.night_mute_enabled)
        night_layout.addWidget(self.night_mute_check)
        time_row = QHBoxLayout()
        self.night_start = QTimeEdit(QTime.fromString(self._automation_settings.night_start, "HH:mm"))
        self.night_end = QTimeEdit(QTime.fromString(self._automation_settings.night_end, "HH:mm"))
        self.night_start.setDisplayFormat("HH:mm")
        self.night_end.setDisplayFormat("HH:mm")
        self.night_start.setEnabled(self.night_mute_check.isChecked())
        self.night_end.setEnabled(self.night_mute_check.isChecked())
        time_row.addWidget(QLabel("Ночное окно"))
        time_row.addWidget(self.night_start)
        time_row.addWidget(QLabel("—"))
        time_row.addWidget(self.night_end)
        time_row.addStretch(1)
        night_layout.addLayout(time_row)
        night_help = QLabel("Команда пищалки — переключатель. Программа отправит её только при подтверждённом включённом звуке и новом переходе на батарею в заданное время.")
        night_help.setObjectName("muted")
        night_help.setWordWrap(True)
        night_layout.addWidget(night_help)
        layout.addWidget(night_panel)

        shutdown_panel = _panel()
        shutdown_layout = QVBoxLayout(shutdown_panel)
        shutdown_layout.setContentsMargins(17, 15, 17, 16)
        self.shutdown_check = QCheckBox("Автоматически выключать ПК при низком заряде ИБП")
        self.shutdown_check.setChecked(self._automation_settings.shutdown_enabled)
        shutdown_layout.addWidget(self.shutdown_check)
        form = QFormLayout()
        self.shutdown_voltage = QDoubleSpinBox()
        self.shutdown_voltage.setRange(0.0, 32.0)
        self.shutdown_voltage.setDecimals(1)
        self.shutdown_voltage.setSingleStep(0.1)
        self.shutdown_voltage.setSuffix(" В")
        self.shutdown_voltage.setSpecialValueText("Не задан")
        self.shutdown_voltage.setValue(self._automation_settings.shutdown_voltage_v)
        self.shutdown_voltage.setToolTip("По твоим наблюдениям: 20,0 В — отключение ИБП.")
        self.shutdown_hold = QSpinBox()
        self.shutdown_hold.setRange(1, 600)
        self.shutdown_hold.setSuffix(" сек")
        self.shutdown_hold.setValue(self._automation_settings.shutdown_hold_seconds)
        form.addRow("Порог батареи, В", self.shutdown_voltage)
        form.addRow("Условие должно держаться", self.shutdown_hold)
        shutdown_layout.addLayout(form)
        shutdown_help = QLabel(
            "При работе от батареи и напряжении не выше порога в течение заданного времени отправляется "
            "S01 (таймер отключения розеток на 1 минуту) и запускается "
            "завершение Windows через 20 секунд. При восстановлении сети программа пытается отменить оба таймера. "
            "Порог можно настроить, пока автоматика выключена. Сама функция остаётся выключенной, пока ты не включишь её отдельно."
        )
        shutdown_help.setObjectName("muted")
        shutdown_help.setWordWrap(True)
        shutdown_layout.addWidget(shutdown_help)
        layout.addWidget(shutdown_panel)

        automation_actions = QHBoxLayout()
        self.automation_apply_status = QLabel("Изменения автоматики применяются по кнопке.")
        self.automation_apply_status.setObjectName("muted")
        self.automation_apply_button = QPushButton("Применить настройки автоматики")
        self.automation_apply_button.setObjectName("primaryButton")
        automation_actions.addWidget(self.automation_apply_status, 1)
        automation_actions.addWidget(self.automation_apply_button)
        layout.addLayout(automation_actions)
        layout.addStretch(1)

        self.night_mute_check.clicked.connect(self._toggle_night_automation)
        self.shutdown_check.clicked.connect(self._toggle_shutdown_automation)
        self.night_start.timeChanged.connect(self._mark_automation_dirty)
        self.night_end.timeChanged.connect(self._mark_automation_dirty)
        self.shutdown_voltage.valueChanged.connect(self._mark_automation_dirty)
        self.shutdown_hold.valueChanged.connect(self._mark_automation_dirty)
        self.automation_apply_button.clicked.connect(self._apply_automation_settings)
        return page

    def _build_settings_page(self) -> QWidget:
        page, layout = self._page_container()
        layout.addWidget(self._page_heading("Настройки и калибровка", "USB-параметры, необязательные оценки и экспорт телеметрии текущего сеанса."))

        usb_panel = _panel()
        usb_layout = QVBoxLayout(usb_panel)
        usb_layout.setContentsMargins(17, 15, 17, 16)
        usb_layout.addWidget(QLabel("Соединение", objectName="sectionTitle"))
        form = QFormLayout()
        self.poll_interval = QDoubleSpinBox()
        self.poll_interval.setRange(2.5, 30.0)
        self.poll_interval.setDecimals(1)
        self.poll_interval.setSingleStep(0.5)
        self.poll_interval.setSuffix(" сек")
        self.poll_interval.setValue(self.worker.poll_interval)
        self.auto_usb_check = QCheckBox("Аппаратно сбрасывать USB-порт после 3 неудачных ответов")
        self.auto_usb_check.setChecked(self.worker.auto_usb_recovery)
        self.auto_usb_check.setToolTip("Сбрасывает только USB-порт ИБП. Для IOCTL требуется запуск от администратора.")
        form.addRow("Интервал опроса", self.poll_interval)
        form.addRow("Восстановление", self.auto_usb_check)
        usb_layout.addLayout(form)
        usb_note = QLabel("Опрос реже 2,5 секунд не поддерживается: на этой модели так снижается риск переполнения буфера USB-моста.")
        usb_note.setObjectName("muted")
        usb_note.setWordWrap(True)
        usb_layout.addWidget(usb_note)
        layout.addWidget(usb_panel)

        alerts_panel = _panel()
        alerts_layout = QVBoxLayout(alerts_panel)
        alerts_layout.setContentsMargins(17, 15, 17, 16)
        alerts_layout.setSpacing(9)
        alerts_layout.addWidget(QLabel("Сеть и уведомления", objectName="sectionTitle"))
        self.alert_notifications_check = QCheckBox("Показывать системные уведомления о состоянии ИБП")
        self.alert_notifications_check.setChecked(self._setting_bool("alert_notifications", True))
        alerts_layout.addWidget(self.alert_notifications_check)
        alert_form = QFormLayout()
        self.voltage_min_input = QDoubleSpinBox()
        self.voltage_min_input.setRange(100.0, 240.0)
        self.voltage_min_input.setDecimals(0)
        self.voltage_min_input.setSuffix(" В")
        self.voltage_min_input.setValue(self._setting_float("voltage_min", 207.0))
        self.voltage_max_input = QDoubleSpinBox()
        self.voltage_max_input.setRange(220.0, 300.0)
        self.voltage_max_input.setDecimals(0)
        self.voltage_max_input.setSuffix(" В")
        self.voltage_max_input.setValue(self._setting_float("voltage_max", 253.0))
        self.voltage_jump_input = QDoubleSpinBox()
        self.voltage_jump_input.setRange(5.0, 80.0)
        self.voltage_jump_input.setDecimals(0)
        self.voltage_jump_input.setSuffix(" В за опрос")
        self.voltage_jump_input.setValue(self._setting_float("voltage_jump", 15.0))
        alert_form.addRow("Нижняя граница сети", self.voltage_min_input)
        alert_form.addRow("Верхняя граница сети", self.voltage_max_input)
        alert_form.addRow("Резкий скачок", self.voltage_jump_input)
        alerts_layout.addLayout(alert_form)
        alerts_note = QLabel("По умолчанию норма — 207–253 В. Скачок определяется по разнице между последовательными опросами.")
        alerts_note.setObjectName("muted")
        alerts_note.setWordWrap(True)
        alerts_layout.addWidget(alerts_note)
        layout.addWidget(alerts_panel)

        estimate_panel = _panel()
        estimate_layout = QVBoxLayout(estimate_panel)
        estimate_layout.setContentsMargins(17, 15, 17, 16)
        estimate_layout.addWidget(QLabel("Оценки и калибровка", objectName="sectionTitle"))
        chemistry = QLabel(f"Химия: {BATTERY_CHEMISTRY} · Блок: 24 В · Ёмкость последовательной сборки: {BATTERY_PACK_AH:.1f} А·ч")
        chemistry.setObjectName("muted")
        estimate_layout.addWidget(chemistry)
        self.soc_check = QCheckBox("Показывать экспериментальный процент заряда по откалиброванному напряжению")
        self.soc_check.setChecked(self._setting_bool("estimate_soc", False))
        self.runtime_check = QCheckBox("Показывать остаток времени с учётом заряда и нагрузки")
        self.runtime_check.setChecked(self._setting_bool("estimate_runtime", False))
        self.watts_check = QCheckBox("Показывать примерные ватты по нагрузке и номиналу 630 Вт")
        self.watts_check.setChecked(self._setting_bool("estimate_watts", False))
        estimate_layout.addWidget(self.watts_check)
        estimate_layout.addWidget(self.soc_check)
        soc_row = QHBoxLayout()
        self.soc_voltage_input = QDoubleSpinBox()
        self.soc_voltage_input.setRange(0.0, 35.0)
        self.soc_voltage_input.setDecimals(2)
        self.soc_voltage_input.setSingleStep(0.1)
        self.soc_voltage_input.setValue(20.0)
        self.soc_voltage_input.setSuffix(" В")
        self.soc_percent_input = QSpinBox()
        self.soc_percent_input.setRange(0, 100)
        self.soc_percent_input.setSuffix(" % заряда")
        self.soc_point_button = QPushButton("Добавить точку")
        self.soc_points_label = QLabel()
        self.soc_points_label.setObjectName("muted")
        soc_row.addWidget(QLabel("Напряжение батареи"))
        soc_row.addWidget(self.soc_voltage_input)
        soc_row.addWidget(self.soc_percent_input)
        soc_row.addWidget(self.soc_point_button)
        soc_row.addStretch(1)
        estimate_layout.addLayout(soc_row)
        estimate_layout.addWidget(self.soc_points_label)
        soc_remove_row = QHBoxLayout()
        soc_remove_row.addWidget(QLabel("Удалить точку заряда"))
        self.soc_remove_combo = QComboBox()
        self.soc_remove_combo.setMinimumWidth(190)
        self.soc_remove_button = QPushButton("Удалить выбранную")
        self.soc_remove_button.setObjectName("dangerButton")
        soc_remove_row.addWidget(self.soc_remove_combo)
        soc_remove_row.addWidget(self.soc_remove_button)
        soc_remove_row.addStretch(1)
        estimate_layout.addLayout(soc_remove_row)
        estimate_layout.addWidget(self.runtime_check)
        points_row = QHBoxLayout()
        self.calibration_load = QSpinBox()
        self.calibration_load.setRange(1, 100)
        self.calibration_load.setSuffix(" % нагрузки")
        self.calibration_minutes = QSpinBox()
        self.calibration_minutes.setRange(1, 600)
        self.calibration_minutes.setSuffix(" мин")
        add_point = QPushButton("Добавить измерение")
        self.calibration_points_label = QLabel("Точки автономности: нет данных")
        self.calibration_points_label.setObjectName("muted")
        points_row.addWidget(self.calibration_load)
        points_row.addWidget(self.calibration_minutes)
        points_row.addWidget(add_point)
        points_row.addStretch(1)
        estimate_layout.addLayout(points_row)
        estimate_layout.addWidget(self.calibration_points_label)
        runtime_remove_row = QHBoxLayout()
        runtime_remove_row.addWidget(QLabel("Удалить точку автономности"))
        self.runtime_remove_combo = QComboBox()
        self.runtime_remove_combo.setMinimumWidth(190)
        self.runtime_remove_button = QPushButton("Удалить выбранную")
        self.runtime_remove_button.setObjectName("dangerButton")
        runtime_remove_row.addWidget(self.runtime_remove_combo)
        runtime_remove_row.addWidget(self.runtime_remove_button)
        runtime_remove_row.addStretch(1)
        estimate_layout.addLayout(runtime_remove_row)
        cal_note = QLabel("Для расчёта укажите точки заряда (напряжение — %) и время разряда от полного заряда при разных нагрузках. Остаток будет пересчитываться по заряду и уменьшаться во время работы от батареи.")
        cal_note.setObjectName("muted")
        cal_note.setWordWrap(True)
        estimate_layout.addWidget(cal_note)
        layout.addWidget(estimate_panel)

        export_panel = _panel()
        export_layout = QHBoxLayout(export_panel)
        export_layout.setContentsMargins(17, 13, 17, 13)
        export_text = QLabel("История хранится только пока программа открыта. При необходимости её можно сохранить в CSV вручную.")
        export_text.setObjectName("muted")
        export_text.setWordWrap(True)
        export_button = QPushButton("Экспортировать CSV")
        apply_button = QPushButton("Применить настройки")
        apply_button.setObjectName("primaryButton")
        self.settings_apply_status = QLabel("Новые изменения применяются кнопкой.")
        self.settings_apply_status.setObjectName("muted")
        export_layout.addWidget(export_text, 1)
        export_layout.addWidget(self.settings_apply_status)
        export_layout.addWidget(apply_button)
        export_layout.addWidget(export_button)
        layout.addWidget(export_panel)
        layout.addStretch(1)

        self.soc_point_button.clicked.connect(self._add_soc_calibration_point)
        self.soc_remove_button.clicked.connect(self._remove_soc_calibration_point)
        add_point.clicked.connect(self._add_calibration_point)
        self.runtime_remove_button.clicked.connect(self._remove_calibration_point)
        apply_button.clicked.connect(self._apply_settings)
        export_button.clicked.connect(self._export_csv)
        self.poll_interval.valueChanged.connect(self._mark_settings_dirty)
        self.auto_usb_check.clicked.connect(self._mark_settings_dirty)
        self.soc_check.clicked.connect(self._mark_settings_dirty)
        self.runtime_check.clicked.connect(self._mark_settings_dirty)
        self.watts_check.clicked.connect(self._mark_settings_dirty)
        self.alert_notifications_check.clicked.connect(self._mark_settings_dirty)
        self.voltage_min_input.valueChanged.connect(self._mark_settings_dirty)
        self.voltage_max_input.valueChanged.connect(self._mark_settings_dirty)
        self.voltage_jump_input.valueChanged.connect(self._mark_settings_dirty)
        self._refresh_calibration_points_label()
        self._refresh_soc_calibration_label()
        return page

    def _build_events_page(self) -> QWidget:
        page, layout = self._page_container()
        layout.addWidget(self._page_heading("События", "Состояние подключения, команды и срабатывания автоматики. Журнал очищается при выходе."))
        self.event_list = QWidget()
        self.event_layout = QVBoxLayout(self.event_list)
        self.event_layout.setContentsMargins(13, 10, 13, 10)
        self.event_layout.setSpacing(0)
        self.events_panel = _panel()
        panel_layout = QVBoxLayout(self.events_panel)
        panel_layout.setContentsMargins(0, 0, 0, 0)
        panel_layout.addWidget(self.event_list)
        layout.addWidget(self.events_panel)
        layout.addStretch(1)
        return page

    def _select_page(self, index: int) -> None:
        if not hasattr(self, "page_stack"):
            return
        self.page_stack.setCurrentIndex(index)
        titles = ("Обзор", "Команды ИБП", "Автоматика", "Настройки", "События")
        self.header_title.setText(titles[index])
        for i, button in enumerate(self.nav_buttons):
            button.setProperty("active", "true" if i == index else "false")
            button.style().unpolish(button)
            button.style().polish(button)

    def _connect_worker(self) -> None:
        self.worker.telemetry_received.connect(self._on_telemetry)
        self.worker.connection_changed.connect(self._on_connection)
        self.worker.event_logged.connect(self._log_event)
        self.worker.metrics_changed.connect(self._on_metrics)
        self.worker.command_finished.connect(self._on_command_finished)

    def _setup_tray(self) -> None:
        pixmap = QPixmap(64, 64)
        pixmap.fill(QColor("#0d171e"))
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor("#59c9ae"), 5))
        painter.drawRoundedRect(5, 5, 54, 54, 15, 15)
        painter.setPen(QPen(QColor("#dce6eb"), 4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawLine(20, 24, 44, 24)
        painter.drawLine(20, 34, 40, 34)
        painter.drawLine(20, 44, 36, 44)
        painter.end()
        icon_path = Path(__file__).with_name("frosty.ico")
        icon = QIcon(str(icon_path)) if icon_path.exists() else QIcon(pixmap)
        self.setWindowIcon(icon)
        app = QApplication.instance()
        if app is not None:
            app.setWindowIcon(icon)
        self.tray = QSystemTrayIcon(icon, self)
        self.tray.setToolTip("Frosty Control · мониторинг ИБП")
        tray_menu = QMenu()
        open_action = QAction("Открыть Frosty Control", self)
        open_action.triggered.connect(self._show_window)
        exit_action = QAction("Завершить работу", self)
        exit_action.triggered.connect(self._exit_application)
        tray_menu.addAction(open_action)
        tray_menu.addSeparator()
        tray_menu.addAction(exit_action)
        self.tray.setContextMenu(tray_menu)
        self.tray.activated.connect(lambda reason: self._show_window() if reason == QSystemTrayIcon.ActivationReason.Trigger else None)
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray.show()

    def _show_window(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def closeEvent(self, event) -> None:
        if QSystemTrayIcon.isSystemTrayAvailable():
            event.ignore()
            self.hide()
            if not self._tray_message_shown:
                self.tray.showMessage("Frosty Control", "Мониторинг продолжится в системном трее.", QSystemTrayIcon.MessageIcon.Information, 2500)
                self._tray_message_shown = True
            return
        answer = QMessageBox.question(self, "Завершить мониторинг?", "Остановить опрос ИБП и закрыть программу?")
        if answer == QMessageBox.StandardButton.Yes:
            self._stop_worker()
            event.accept()
        else:
            event.ignore()

    def _exit_application(self) -> None:
        self._stop_worker()
        QApplication.quit()

    def _stop_worker(self) -> None:
        if self.worker.isRunning():
            self.worker.request_stop()
            self.worker.wait(12000)

    def _on_connection(self, state: str, message: str) -> None:
        self.current_status = state
        self.connection_pill.setText({
            "connecting": "Поиск ИБП",
            "connected": "ИБП подключён",
            "degraded": "Проблемы связи",
            "recovering": "Восстановление",
            "disconnected": "Нет связи",
            "error": "Ошибка",
            "stopped": "Остановлен",
        }.get(state, state))
        status_style = "normal" if state == "connected" else "warning"
        if state in {"disconnected", "error"}:
            status_style = "error"
        self.connection_pill.setProperty("status", status_style)
        self.connection_pill.style().unpolish(self.connection_pill)
        self.connection_pill.style().polish(self.connection_pill)
        if state in {"degraded", "recovering", "disconnected", "error"}:
            self.connection_pill.setToolTip(message)

    def _on_telemetry(self, data: Telemetry) -> None:
        now = datetime.now()
        self.current_data = data
        self.samples.append((now, data))
        self.cards["vin"].set_value(f"{data.vin:.1f}")
        self.cards["vout"].set_value(f"{data.vout:.1f}")
        self.cards["load"].set_value(f"{data.load_pct}")
        self.cards["battery"].set_value(f"{data.battery_v:.1f}")
        self.cards["frequency"].set_value(f"{data.frequency_hz:.1f}")
        self._refresh_estimate_cards(data, now)
        self._update_overview_status(data, now)
        self._refresh_charts()
        for action in self.automation.observe(data, now):
            self._execute_automation_action(action)

    def _refresh_estimate_cards(self, data: Telemetry, now: datetime | None = None) -> None:
        now = now or datetime.now()
        watts = round(630 * data.load_pct / 100)
        if self._setting_bool("estimate_watts", False):
            self.cards["watts"].set_value(f"{watts}")
        else:
            self.cards["watts"].set_value("—")

        charge = None
        if self._setting_bool("estimate_soc", False):
            charge = estimate_battery_percent(data.battery_v, self._load_soc_points())
        self.cards["charge"].set_value(
            f"{charge}" if charge is not None else "—",
        )

        runtime_seconds: float | None = None
        runtime_text = "—"
        on_battery = not data.on_ac or data.test_active
        if not on_battery:
            self._runtime_battery_started_at = None
            self._runtime_battery_start_seconds = None
            runtime_text = "ОТ СЕТИ"
        elif self._setting_bool("estimate_runtime", False):
            full_runtime_minutes = estimate_runtime_minutes(data.load_pct, self._load_calibration_points())
            if full_runtime_minutes is not None:
                charge = estimate_battery_percent(data.battery_v, self._load_soc_points())
                if charge is not None:
                    charge_based_seconds = max(0.0, full_runtime_minutes * 60 * charge / 100)
                    if self._runtime_battery_started_at is None:
                        self._runtime_battery_started_at = now
                        self._runtime_battery_start_seconds = charge_based_seconds
                    elapsed = max(0.0, (now - self._runtime_battery_started_at).total_seconds())
                    timer_seconds = max(0.0, (self._runtime_battery_start_seconds or 0.0) - elapsed)
                    runtime_seconds = min(charge_based_seconds, timer_seconds)
        else:
            self._runtime_battery_started_at = None
            self._runtime_battery_start_seconds = None

        if runtime_seconds is not None:
            minutes, seconds = divmod(max(0, int(runtime_seconds)), 60)
            runtime_text = f"{minutes}:{seconds:02d}"
        self.cards["runtime"].set_value(runtime_text)

    def _status_field(self, label: QLabel, text: str, status: str = "") -> None:
        label.setText(text)
        label.setProperty("status", status)
        label.style().unpolish(label)
        label.style().polish(label)

    def _track_alert_state(
        self,
        key: str,
        state: str,
        alert_text: str,
        recovery_text: str,
        *,
        severity: str = "warning",
        title: str = "Состояние питания",
    ) -> None:
        previous = self._alert_states.get(key)
        self._alert_states[key] = state
        if state in {"normal", "inactive", "mains"}:
            if previous is not None and previous not in {"normal", "inactive", "mains"}:
                self._log_event(recovery_text)
                self._send_tray_notification(
                    title, recovery_text, "info", key=key, cooldown_seconds=60,
                )
            return
        if state == previous:
            return
        prefix = "Событие" if severity == "info" else "Предупреждение"
        self._log_event(f"{prefix}: {alert_text}")
        self._send_tray_notification(title, alert_text, severity, key=key, cooldown_seconds=60)

    def _send_tray_notification(
        self,
        title: str,
        message: str,
        severity: str,
        *,
        key: str | None = None,
        cooldown_seconds: int = 30,
    ) -> None:
        if not self._setting_bool("alert_notifications", True):
            return
        if not hasattr(self, "tray") or not QSystemTrayIcon.isSystemTrayAvailable():
            return
        now = datetime.now()
        rate_key = key or title
        previous = self._notification_sent_at.get(rate_key)
        if previous is not None and (now - previous).total_seconds() < cooldown_seconds:
            return
        icon = {
            "error": QSystemTrayIcon.MessageIcon.Critical,
            "warning": QSystemTrayIcon.MessageIcon.Warning,
            "info": QSystemTrayIcon.MessageIcon.Information,
        }.get(severity, QSystemTrayIcon.MessageIcon.Warning)
        self.tray.showMessage(title, message, icon, 5000)
        self._notification_sent_at[rate_key] = now

    def _update_overview_status(self, data: Telemetry, now: datetime) -> None:
        low = self._setting_float("voltage_min", 207.0)
        high = self._setting_float("voltage_max", 253.0)
        jump_limit = self._setting_float("voltage_jump", 15.0)
        if low >= high:
            low, high = 207.0, 253.0

        if data.vin < low:
            voltage_state = "low"
            voltage_label = f"Сеть: низкое напряжение · {data.vin:.1f} В"
            voltage_message = f"Входное напряжение ниже порога: {data.vin:.1f} В (порог {low:.0f} В)."
            voltage_style = "warning"
        elif data.vin > high:
            voltage_state = "high"
            voltage_label = f"Сеть: высокое напряжение · {data.vin:.1f} В"
            voltage_message = f"Входное напряжение выше порога: {data.vin:.1f} В (порог {high:.0f} В)."
            voltage_style = "warning"
        else:
            voltage_state = "normal"
            voltage_label = f"Сеть: норма · {data.vin:.1f} В"
            voltage_message = "Входное напряжение вернулось в заданный диапазон."
            voltage_style = "good"
        self._status_field(self.line_status, voltage_label, voltage_style)
        self._track_alert_state(
            "voltage", voltage_state, voltage_message,
            "Входное напряжение вернулось в заданный диапазон.",
            title="Напряжение сети",
        )

        power_text = "Питание: тест аккумуляторов" if data.test_active else (
            "Питание: от сети" if data.on_ac else "Питание: от аккумуляторов"
        )
        self._status_field(
            self.power_status, power_text,
            "good" if data.on_ac and not data.test_active else ("warning" if not data.test_active else ""),
        )
        if not data.test_active:
            self._track_alert_state(
                "power", "mains" if data.on_ac else "battery",
                "ИБП перешёл на питание от аккумуляторов.",
                "Питание от сети восстановлено.",
                title="Режим питания",
            )

        self._status_field(
            self.avr_status,
            "AVR: стабилизирует сейчас" if data.avr_active else "AVR: не активен",
            "good" if data.avr_active else "",
        )
        self._track_alert_state(
            "avr", "active" if data.avr_active else "inactive",
            "AVR начал стабилизировать напряжение.",
            "AVR завершил коррекцию напряжения.",
            severity="info", title="AVR",
        )

        line_text = "Line-interactive: да" if data.line_interactive else "Line-interactive: не подтверждён"
        self._status_field(self.topology_status, line_text, "good" if data.line_interactive else "warning")
        self._track_alert_state(
            "line_interactive", "active" if data.line_interactive else "inactive",
            "ИБП подтвердил режим Line-interactive.",
            "Режим Line-interactive больше не подтверждается.",
            severity="info", title="Line-interactive",
        )
        self._track_alert_state(
            "ups_failed", "failed" if data.ups_failed else "normal",
            "ИБП сообщает о неисправности.",
            "Флаг неисправности ИБП сброшен.", severity="error", title="Неисправность ИБП",
        )
        self._track_alert_state(
            "battery_low", "low" if data.battery_low else "normal",
            "ИБП сообщает о низком заряде аккумуляторов.",
            "Предупреждение ИБП о низком заряде снято.", title="Низкий заряд",
        )

        jump_message = ""
        recent_reading = (
            self._last_vin_at is not None
            and (now - self._last_vin_at).total_seconds() <= max(10.0, self.worker.poll_interval * 2)
        )
        previous_in_range = self._last_vin is not None and low <= self._last_vin <= high
        if recent_reading and previous_in_range and abs(data.vin - self._last_vin) >= jump_limit and voltage_state == "normal":
            jump = data.vin - self._last_vin
            jump_message = f"Резкий скачок входного напряжения: {self._last_vin:.1f} → {data.vin:.1f} В (изменение {abs(jump):.1f} В между опросами)."
            self._jump_alert_until = now + timedelta(seconds=20)
            self._jump_alert_text = jump_message
            if self._last_jump_at is None or (now - self._last_jump_at).total_seconds() >= 120:
                self._last_jump_at = now
                self._log_event(jump_message)
                self._send_tray_notification(
                    "Скачок напряжения", jump_message, "warning",
                    key="voltage_jump", cooldown_seconds=120,
                )
            self.alert_text.setProperty("status", "warning")
            self.alert_text.setText(jump_message)
            self.alert_banner.setProperty("status", "warning")
            self.alert_banner.style().unpolish(self.alert_banner)
            self.alert_banner.style().polish(self.alert_banner)
            self.alert_banner.show()

        self._last_vin = data.vin
        self._last_vin_at = now
        if jump_message:
            return

        current_alert: tuple[str, str] | None = None
        if voltage_state != "normal":
            current_alert = (voltage_message, "warning")
        elif data.ups_failed:
            current_alert = ("ИБП сообщает о неисправности.", "error")
        elif data.battery_low:
            current_alert = ("Низкий заряд аккумуляторов по сигналу ИБП.", "warning")
        elif data.test_active:
            current_alert = ("Выполняется тест аккумуляторов.", "info")
        elif not data.on_ac:
            current_alert = ("ИБП питает нагрузку от аккумуляторов.", "warning")
        elif self._jump_alert_until and now < self._jump_alert_until:
            current_alert = (self._jump_alert_text, "warning")

        if current_alert is None:
            self.alert_banner.hide()
            return
        message, severity = current_alert
        self.alert_text.setText(message)
        self.alert_banner.setProperty("status", severity)
        self.alert_banner.style().unpolish(self.alert_banner)
        self.alert_banner.style().polish(self.alert_banner)
        self.alert_banner.show()

    def _refresh_charts(self, *_args) -> None:
        if not hasattr(self, "chart_voltage"):
            return
        seconds = int(self.range_combo.currentData()) if hasattr(self, "range_combo") else 900
        samples = list(self.samples)
        self.chart_voltage.set_data(samples, seconds)
        self.chart_load.set_data(samples, seconds)
        self.chart_battery.set_data(samples, seconds)

    def _on_metrics(self, metrics: dict) -> None:
        self._last_metrics = metrics
        if hasattr(self, "health_summary"):
            self.health_summary.setText(
                f"Переподключений: {metrics.get('reconnects', 0)}   ·   "
                f"Сбоев подряд: {metrics.get('consecutive_failures', 0)}   ·   "
                f"Сбросов USB: {metrics.get('usb_resets', 0)}   ·   "
                f"Последний ответ: {metrics.get('last_packet', '—')}"
            )

    def _log_event(self, message: str) -> None:
        if not hasattr(self, "event_layout"):
            return
        row = QFrame()
        row.setObjectName("eventRow")
        line = QHBoxLayout(row)
        line.setContentsMargins(12, 10, 12, 10)
        time_label = QLabel(datetime.now().strftime("%H:%M:%S"))
        time_label.setObjectName("muted")
        time_label.setFixedWidth(68)
        message_label = QLabel(message)
        message_label.setWordWrap(True)
        line.addWidget(time_label)
        line.addWidget(message_label, 1)
        self.event_layout.insertWidget(0, row)
        while self.event_layout.count() > 150:
            item = self.event_layout.takeAt(self.event_layout.count() - 1)
            if item.widget():
                item.widget().deleteLater()

    def _on_command_finished(self, command: str, success: bool, message: str) -> None:
        self._log_event(("✓ " if success else "Ошибка: ") + message)
        if not success:
            self.tray.showMessage("Команда не отправлена", message, QSystemTrayIcon.MessageIcon.Warning, 3500)

    def _confirm_and_send(self, command: str, text: str) -> None:
        if QMessageBox.question(self, "Подтвердите действие", text) != QMessageBox.StandardButton.Yes:
            return
        self.worker.send_command(command)

    def _toggle_beeper(self) -> None:
        action = "приглушить" if self.current_data and self.current_data.beeper_on else "включить"
        self._confirm_and_send("Q", f"Команда Q переключает состояние пищалки. Сейчас программа считает, что нужно {action} звук. Выполнить?")

    def _schedule_outlets(self) -> None:
        minutes = self.outlet_minutes.value()
        command = f"S{minutes:02d}"
        if QMessageBox.question(
            self,
            "Выключение розеток ИБП",
            f"Отправить {command}: отключить розетки примерно через {minutes} мин? Питание подключённого оборудования пропадёт.",
        ) == QMessageBox.StandardButton.Yes:
            self.worker.send_command(command)

    def _manual_usb_reset(self) -> None:
        if QMessageBox.question(
            self,
            "Перезапустить USB-порт",
            "USB-порт ИБП будет кратковременно отключён и подключён снова. ИБП и его выходы питания не выключаются. Продолжить?",
        ) == QMessageBox.StandardButton.Yes:
            self.worker.request_usb_reset()

    def _toggle_night_automation(self) -> None:
        enabled = self.night_mute_check.isChecked()
        if enabled and QMessageBox.question(
            self,
            "Включить ночное управление пищалкой?",
            "При переходе на батарею в указанное время программа отправит команду переключения пищалки, если по телеметрии она включена. Включить?",
        ) != QMessageBox.StandardButton.Yes:
            self.night_mute_check.setChecked(False)
            enabled = False
        self.night_start.setEnabled(enabled)
        self.night_end.setEnabled(enabled)
        self._automation_settings.night_mute_enabled = enabled
        self._save_automation_settings()

    def _toggle_shutdown_automation(self) -> None:
        enabled = self.shutdown_check.isChecked()
        if enabled and self.shutdown_voltage.value() <= 0:
            QMessageBox.warning(self, "Укажите порог", "Порог должен быть больше 0 В.")
            self.shutdown_check.setChecked(False)
            enabled = False
        elif enabled and QMessageBox.question(
            self,
            "Включить автоматическое завершение работы?",
            "При работе от батареи и устойчивом падении напряжения ниже заданного порога программа отправит ИБП команду S01 и начнёт завершение Windows через 20 секунд. Включать только после контролируемых испытаний. Продолжить?",
        ) != QMessageBox.StandardButton.Yes:
            self.shutdown_check.setChecked(False)
            enabled = False
        self._automation_settings.shutdown_enabled = enabled
        if not enabled and self.automation.shutdown_scheduled:
            self._cancel_pending_shutdown()
        self._save_automation_settings()

    def _apply_automation_settings(self) -> None:
        self._automation_settings.night_mute_enabled = self.night_mute_check.isChecked()
        self._automation_settings.shutdown_enabled = self.shutdown_check.isChecked()
        self._save_automation_settings()
        self.settings.sync()
        active = "автоматика включена" if (
            self._automation_settings.night_mute_enabled or self._automation_settings.shutdown_enabled
        ) else "автоматика остаётся выключенной"
        self.automation_apply_status.setText(f"Применено · {active}")
        self._log_event("Настройки автоматики применены.")

    def _mark_automation_dirty(self, *_args) -> None:
        self.automation_apply_status.setText("Есть изменения · нажми «Применить настройки автоматики».")

    def _mark_settings_dirty(self, *_args) -> None:
        self.settings_apply_status.setText("Есть изменения · нажми «Применить настройки».")

    def _save_automation_settings(self, *_args) -> None:
        if hasattr(self, "night_start"):
            self._automation_settings.night_start = self.night_start.time().toString("HH:mm")
            self._automation_settings.night_end = self.night_end.time().toString("HH:mm")
        if hasattr(self, "shutdown_voltage"):
            self._automation_settings.shutdown_voltage_v = self.shutdown_voltage.value()
            self._automation_settings.shutdown_hold_seconds = self.shutdown_hold.value()
        self.automation.settings = self._automation_settings
        self.settings.setValue("auto_night_mute", self._automation_settings.night_mute_enabled)
        self.settings.setValue("night_start", self._automation_settings.night_start)
        self.settings.setValue("night_end", self._automation_settings.night_end)
        self.settings.setValue("auto_shutdown", self._automation_settings.shutdown_enabled)
        self.settings.setValue("shutdown_voltage", self._automation_settings.shutdown_voltage_v)
        self.settings.setValue("shutdown_hold", self._automation_settings.shutdown_hold_seconds)
        if hasattr(self, "automation_apply_status"):
            self.automation_apply_status.setText("Настройки автоматики сохранены.")

    def _execute_automation_action(self, action: AutomationAction) -> None:
        self._log_event(action.message)
        if action.kind == "mute_beeper":
            self.worker.send_command("Q")
        elif action.kind == "schedule_shutdown":
            self.worker.send_command("S01")
            result = self._run_shutdown("/s", "/t", "20")
            self.shutdown_process_active = result
            if not result:
                self._log_event("Windows не приняла команду завершения работы; проверьте журнал событий.")
        elif action.kind == "cancel_shutdown":
            self._cancel_pending_shutdown()

    def _run_shutdown(self, *args: str) -> bool:
        try:
            result = subprocess.run(
                ["shutdown", *args],
                capture_output=True,
                text=True,
                timeout=5,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                check=False,
            )
            if result.returncode != 0:
                self._log_event((result.stderr or result.stdout or "Команда Windows вернула ошибку.").strip())
                return False
            return True
        except (OSError, subprocess.TimeoutExpired) as exc:
            self._log_event(f"Не удалось выполнить команду завершения Windows: {exc}")
            return False

    def _cancel_pending_shutdown(self) -> None:
        self.worker.send_command("C")
        if self.shutdown_process_active:
            self._run_shutdown("/a")
            self.shutdown_process_active = False

    def _save_usb_settings(self, *_args) -> None:
        self.worker.set_poll_interval(self.poll_interval.value())
        self.worker.set_auto_usb_recovery(self.auto_usb_check.isChecked())
        self.settings.setValue("poll_interval", self.poll_interval.value())
        self.settings.setValue("auto_usb_recovery", self.auto_usb_check.isChecked())

    def _save_estimate_settings(self, *_args) -> None:
        self.settings.setValue("estimate_soc", self.soc_check.isChecked())
        self.settings.setValue("estimate_runtime", self.runtime_check.isChecked())
        self.settings.setValue("estimate_watts", self.watts_check.isChecked())

    def _save_alert_settings(self) -> None:
        self.settings.setValue("alert_notifications", self.alert_notifications_check.isChecked())
        self.settings.setValue("voltage_min", self.voltage_min_input.value())
        self.settings.setValue("voltage_max", self.voltage_max_input.value())
        self.settings.setValue("voltage_jump", self.voltage_jump_input.value())

    def _apply_settings(self) -> None:
        if self.voltage_min_input.value() >= self.voltage_max_input.value():
            QMessageBox.warning(self, "Проверьте диапазон", "Нижняя граница сети должна быть меньше верхней.")
            return
        self._save_usb_settings()
        self._save_estimate_settings()
        self._save_alert_settings()
        self.settings.sync()
        if self.current_data is not None:
            now = datetime.now()
            self._refresh_estimate_cards(self.current_data, now)
            self._update_overview_status(self.current_data, now)
        self.settings_apply_status.setText("Применено")
        self._log_event("Настройки применены.")

    def _load_soc_points(self) -> list[tuple[float, int]] | None:
        try:
            raw = json.loads(str(self.settings.value("soc_points", "[]")))
            points = [(float(item[0]), int(item[1])) for item in raw]
            if not points:
                if not self.settings.contains("soc_points"):
                    return list(USER_CONFIRMED_SOC_CALIBRATION)
                return []
            return sorted(points)
        except (TypeError, ValueError, IndexError, json.JSONDecodeError):
            return None

    def _add_soc_calibration_point(self) -> None:
        points = self._load_soc_points() or []
        voltage = round(self.soc_voltage_input.value(), 2)
        percent = self.soc_percent_input.value()
        points = [point for point in points if round(point[0], 2) != voltage]
        points.append((voltage, percent))
        points.sort()
        self.settings.setValue("soc_points", json.dumps(points))
        self._refresh_soc_calibration_label()
        self._log_event(f"Добавлена калибровочная точка батареи: {voltage:.2f} В = {percent}%.")

    def _remove_soc_calibration_point(self) -> None:
        point = self.soc_remove_combo.currentData()
        points = self._load_soc_points() or []
        if point not in points:
            return
        points.remove(point)
        self.settings.setValue("soc_points", json.dumps(points))
        self._refresh_soc_calibration_label()
        self._log_event(f"Удалена калибровочная точка батареи: {point[0]:.2f} В = {point[1]}%.")

    def _refresh_soc_calibration_label(self) -> None:
        if not hasattr(self, "soc_points_label"):
            return
        points = self._load_soc_points()
        if not points:
            text = "Точки заряда: нет данных"
        else:
            text = "Точки заряда: " + " · ".join(f"{volts:.2f} В = {pct}%" for volts, pct in points)
        self.soc_points_label.setText(text)
        self.soc_remove_combo.clear()
        for point in points or []:
            self.soc_remove_combo.addItem(f"{point[0]:.2f} В = {point[1]}%", point)
        has_points = bool(points)
        self.soc_remove_combo.setEnabled(has_points)
        self.soc_remove_button.setEnabled(has_points)

    def _load_calibration_points(self) -> list[tuple[int, int]] | None:
        try:
            raw = json.loads(str(self.settings.value("runtime_points", "[]")))
            points = [(int(item[0]), int(item[1])) for item in raw]
            return points or None
        except (TypeError, ValueError, IndexError, json.JSONDecodeError):
            return None

    def _add_calibration_point(self) -> None:
        points = self._load_calibration_points() or []
        load, minutes = self.calibration_load.value(), self.calibration_minutes.value()
        points = [point for point in points if point[0] != load]
        points.append((load, minutes))
        points.sort()
        self.settings.setValue("runtime_points", json.dumps(points))
        self._refresh_calibration_points_label()
        self._save_estimate_settings()

    def _remove_calibration_point(self) -> None:
        point = self.runtime_remove_combo.currentData()
        points = self._load_calibration_points() or []
        if point not in points:
            return
        points.remove(point)
        self.settings.setValue("runtime_points", json.dumps(points))
        self._refresh_calibration_points_label()
        self._save_estimate_settings()
        self._log_event(f"Удалена точка автономности: {point[0]}% нагрузки → {point[1]} мин.")

    def _refresh_calibration_points_label(self) -> None:
        if not hasattr(self, "calibration_points_label"):
            return
        points = self._load_calibration_points()
        if not points:
            text = "Точки автономности: нет данных"
        else:
            text = "Точки автономности: " + " · ".join(f"{load}% → {mins} мин" for load, mins in points)
        self.calibration_points_label.setText(text)
        self.runtime_remove_combo.clear()
        for point in points or []:
            self.runtime_remove_combo.addItem(f"{point[0]}% → {point[1]} мин", point)
        has_points = bool(points)
        self.runtime_remove_combo.setEnabled(has_points)
        self.runtime_remove_button.setEnabled(has_points)

    def _export_csv(self) -> None:
        if not self.samples:
            QMessageBox.information(self, "Нет данных", "В этом сеансе ещё не получена телеметрия.")
            return
        path, _ = QFileDialog.getSaveFileName(self, "Экспорт телеметрии", "frosty-session.csv", "CSV (*.csv)")
        if not path:
            return
        try:
            with open(path, "w", newline="", encoding="utf-8-sig") as file:
                writer = csv.writer(file, delimiter=";")
                writer.writerow(["Время", "Вход В", "Вход при сбое В", "Выход В", "Нагрузка %", "Частота Гц", "Аккумулятор В", "Температура C", "Сеть", "AVR", "Батарея низкая", "Биты"])
                for stamp, data in self.samples:
                    writer.writerow([
                        stamp.isoformat(timespec="seconds"), data.vin, data.vin_fault, data.vout,
                        data.load_pct, data.frequency_hz, data.battery_v, data.temperature_c,
                        "Сеть" if data.on_ac else "Батарея", data.avr_active, data.battery_low, data.bits,
                    ])
            QMessageBox.information(self, "Экспорт завершён", f"Записано строк: {len(self.samples)}")
        except OSError as exc:
            QMessageBox.critical(self, "Ошибка экспорта", str(exc))

