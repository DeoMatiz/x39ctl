"""Main window: sidebar navigation, shared banner and page wiring."""

from __future__ import annotations

import math
import sys
from collections.abc import Callable
from functools import partial
from pathlib import Path

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, Qt, QTimer
from PySide6.QtGui import QCloseEvent, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QMainWindow,
    QProgressBar,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .._version import __version__
from ..backup import default_backup_dir
from .page_about import AboutPage
from .page_dpi import DpiPage
from .page_lighting import LightingPage
from .page_macros import MacrosPage
from .page_overview import OverviewPage
from .page_presets import PresetsPage
from .page_sensor import SensorPage
from .painters import animations_enabled
from .service import DeviceService, DeviceState
from .sidebar import Sidebar
from .widgets import InfoBanner, make_button, make_label

#: Sidebar entries in page order: (title, tooltip).
_NAV_ITEMS: tuple[tuple[str, str], ...] = (
    ("Обзор", "Текущее состояние мыши"),
    ("Сенсор и DPI", "Ступени чувствительности"),
    ("Подсветка", "RGB-эффекты и цвета"),
    ("Кнопки", "Бинды и макросы"),
    ("Профили", "Пресеты и резервные копии"),
    ("Настройки", "Об устройстве и программе"),
)

#: Line icon drawn for each sidebar entry.
_NAV_ICONS: tuple[str, ...] = ("overview", "dpi", "lighting", "macros", "presets", "settings")

#: Section caption inserted above the given page index.
_NAV_SECTIONS: dict[int, str] = {}

#: Page index of the macros page (opened when a mouse button is clicked).
_MACROS_INDEX = 3

#: Page index of the presets page (reloaded when it is opened).
_PRESETS_INDEX = 4

_DRY_RUN_TEXT = "Включён режим dry-run: x39ctl читает мышь и только имитирует запись, на устройство ничего не отправляется."

#: Skip a background poll while the user touched the mouse or keyboard more
#: recently than this. Every poll briefly enters the mouse's configuration
#: mode, and the X-39 PRO ignores ordinary clicks while it is busy with
#: vendor reports, so polling during active use makes the left button feel
#: unreliable. Polls resume as soon as the mouse rests for a moment.
_POLL_IDLE_GUARD_SECONDS = 1.2


def _system_idle_seconds() -> float:
    """Seconds since the last mouse or keyboard input (Windows only).

    On other platforms there is no portable idle probe, so polling is never
    gated there.
    """
    if sys.platform != "win32":
        return math.inf
    try:
        import ctypes
        from ctypes import wintypes

        class _LastInputInfo(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]

        info = _LastInputInfo()
        info.cbSize = ctypes.sizeof(info)
        if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info)):
            return math.inf
        now = int(ctypes.windll.kernel32.GetTickCount64()) & 0xFFFFFFFF
        elapsed_ms = (now - int(info.dwTime)) & 0xFFFFFFFF
        return elapsed_ms / 1000.0
    except Exception:
        return math.inf


class MainWindow(QMainWindow):
    """The x39ctl application window."""

    def __init__(
        self,
        service: DeviceService,
        *,
        backup_dir: Path | None = None,
        dry_run: bool = False,
        auto_refresh: bool = True,
        poll_interval_ms: int = 1500,
        idle_probe: Callable[[], float] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.service = service
        self._backup_dir = Path(backup_dir) if backup_dir is not None else default_backup_dir()
        self._connected = False
        self._busy = False
        self._dry_run = dry_run
        self._poll_interval_ms = poll_interval_ms
        self._idle_probe: Callable[[], float] = idle_probe or _system_idle_seconds
        self._page_fade: QPropertyAnimation | None = None
        self._fade_target: QWidget | None = None
        self._shortcuts: list[QShortcut] = []

        self.setWindowTitle("x39ctl — E-YOOSO X-39 PRO")
        self.resize(1280, 820)
        self.setMinimumSize(1000, 700)

        root = QWidget()
        root.setObjectName("Root")
        self.setCentralWidget(root)
        root_layout = QHBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        root_layout.addWidget(self._build_sidebar())

        content = QWidget()
        content.setObjectName("Content")
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(0)
        root_layout.addWidget(content, 1)

        # -- banner area ---------------------------------------------------
        self._banner_box = QWidget()
        self._banner_layout = QVBoxLayout(self._banner_box)
        self._banner_layout.setContentsMargins(0, 0, 0, 0)
        self._banner_layout.setSpacing(0)
        self.banner = InfoBanner()
        self.banner.hide()
        self.banner.closed.connect(self._on_banner_closed)
        self._banner_layout.addWidget(self.banner)
        content_layout.addWidget(self._banner_box)

        self._banner_timer = QTimer(self)
        self._banner_timer.setSingleShot(True)
        self._banner_timer.setInterval(6000)
        self._banner_timer.timeout.connect(self._on_banner_timeout)

        # -- pages ---------------------------------------------------------
        self.stack = QStackedWidget()
        self.overview = OverviewPage()
        self.dpi_page = DpiPage(service)
        self.sensor_page = SensorPage(service)
        self.dpi_host = QStackedWidget()
        self.dpi_host.addWidget(self.sensor_page)
        advanced = QWidget()
        advanced_layout = QVBoxLayout(advanced)
        advanced_layout.setContentsMargins(0, 8, 0, 0)
        back = make_button("← Назад к сенсору", variant="ghost")
        back.clicked.connect(lambda: self.dpi_host.setCurrentIndex(0))
        advanced_layout.addWidget(back, 0, Qt.AlignmentFlag.AlignLeft)
        advanced_layout.addWidget(self.dpi_page)
        self.dpi_host.addWidget(advanced)
        self.sensor_page.advancedRequested.connect(lambda: self.dpi_host.setCurrentIndex(1))
        self.sensor_page.device_view.buttonActivated.connect(self._open_binding)
        self.lighting_page = LightingPage(service)
        self.macros_page = MacrosPage(service)
        self.presets_page = PresetsPage(service, backup_dir=self._backup_dir)
        self.about_page = AboutPage(backup_dir=self._backup_dir)
        self._pages: list[QWidget] = [
            self.overview,
            self.dpi_host,
            self.lighting_page,
            self.macros_page,
            self.presets_page,
            self.about_page,
        ]
        for page in self._pages:
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QFrame.Shape.NoFrame)
            scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            scroll.setWidget(page)
            self.stack.addWidget(scroll)
        content_layout.addWidget(self.stack, 1)

        # -- status bar ----------------------------------------------------
        status_bar = QFrame()
        status_bar.setObjectName("StatusBar")
        status_layout = QHBoxLayout(status_bar)
        status_layout.setContentsMargins(28, 6, 24, 6)
        status_layout.setSpacing(12)
        self.busy_label = make_label("Ожидание мыши", "dim")
        self.busy_label.setMinimumWidth(150)
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setTextVisible(False)
        self.progress.setFixedWidth(110)
        self.progress.hide()
        status_layout.addWidget(self.busy_label)
        status_layout.addWidget(self.progress)
        status_layout.addStretch(1)
        status_layout.addWidget(make_label("Неофициальная утилита · не связана с Redragon и E-YOOSO", "dim"))
        content_layout.addWidget(status_bar)

        # -- background polling -------------------------------------------
        self._poll_timer = QTimer(self)
        self._poll_timer.setInterval(poll_interval_ms if poll_interval_ms > 0 else 1500)
        self._poll_timer.timeout.connect(self._on_poll_timer)

        # -- wiring --------------------------------------------------------
        service.stateChanged.connect(self._apply_state)
        service.liveStateChanged.connect(self._apply_live_state)
        service.connectionChanged.connect(self._set_connected)
        service.busyChanged.connect(self._set_busy)
        service.busyLabel.connect(self._set_busy_label)
        service.errorRaised.connect(self._on_error)
        for page in (
            self.sensor_page,
            self.dpi_page,
            self.lighting_page,
            self.macros_page,
            self.presets_page,
        ):
            page.message.connect(self._show_banner)
        self.overview.refreshRequested.connect(self.refresh)
        self.overview.backupRequested.connect(self.presets_page.backup_everything)
        self.overview.mouse_view.buttonActivated.connect(self._open_binding)
        self.about_page.dryRunToggled.connect(self._set_dry_run)
        self.about_page.set_dry_run(dry_run)

        # -- keyboard shortcuts -------------------------------------------
        for sequence in ("Ctrl+R", "F5"):
            self._add_shortcut(sequence, self.refresh)
        for index in range(len(_NAV_ITEMS)):
            self._add_shortcut(f"Ctrl+{index + 1}", partial(self.navigate, index))
        self._add_shortcut("Ctrl+S", self._save_current_macro)

        self._nav_buttons[0].setChecked(True)
        for page in (*self._pages, self.sensor_page, self.dpi_page):
            setter = getattr(page, "set_connected", None)
            if setter is not None:
                setter(False)
        if dry_run:
            self._show_banner("warning", _DRY_RUN_TEXT)
        if auto_refresh:
            QTimer.singleShot(0, self.refresh)
        if poll_interval_ms > 0:
            self._poll_timer.start()

    # -- construction ------------------------------------------------------
    def _build_sidebar(self) -> QFrame:
        sidebar = Sidebar(_NAV_ITEMS, _NAV_ICONS, _NAV_SECTIONS, version=__version__)
        self.sidebar = sidebar
        self._nav_group = sidebar._nav_group
        self._nav_buttons = list(sidebar._nav_buttons)
        for index, button in enumerate(self._nav_buttons):
            button.clicked.connect(lambda _checked=False, value=index: self.navigate(value))
        self.status_pill = sidebar.status_pill
        self.refresh_button = sidebar.refresh_button
        self.refresh_button.clicked.connect(self.refresh)
        return sidebar

    # -- navigation --------------------------------------------------------
    def _add_shortcut(self, sequence: str, callback: Callable[[], None]) -> None:
        shortcut = QShortcut(QKeySequence(sequence), self)
        shortcut.setContext(Qt.ShortcutContext.ApplicationShortcut)
        shortcut.activated.connect(callback)
        self._shortcuts.append(shortcut)

    def _save_current_macro(self) -> None:
        """Ctrl+S saves only while the Macros page is on screen."""
        if self.stack.currentIndex() == _MACROS_INDEX:
            self.macros_page.save_macro()

    def navigate(self, index: int) -> None:
        """Show the page at *index* (0 = Overview)."""
        if not 0 <= index < len(self._pages):
            return
        changed = self.stack.currentIndex() != index
        self.stack.setCurrentIndex(index)
        button = self._nav_buttons[index]
        if not button.isChecked():
            button.setChecked(True)
        if changed:
            self._animate_page_in()
            self.sidebar.set_active(index)
        if index == _PRESETS_INDEX:
            self.presets_page.reload()

    def _animate_page_in(self) -> None:
        """Fade the newly opened page in unless reduced motion is requested."""
        if self._page_fade is not None:
            self._page_fade.stop()
            self._page_fade = None
        if self._fade_target is not None:
            self._fade_target.setGraphicsEffect(None)  # type: ignore[arg-type]
            self._fade_target = None
        if not animations_enabled():
            return
        current = self.stack.currentWidget()
        if current is None:
            return
        effect = QGraphicsOpacityEffect(current)
        current.setGraphicsEffect(effect)
        animation = QPropertyAnimation(effect, b"opacity", self)
        animation.setDuration(140)
        animation.setStartValue(0.55)
        animation.setEndValue(1.0)
        animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        animation.finished.connect(lambda target=current: self._finish_page_fade(target))
        self._page_fade = animation
        self._fade_target = current
        animation.start()

    def _finish_page_fade(self, target: QWidget) -> None:
        if self._fade_target is target:
            target.setGraphicsEffect(None)  # type: ignore[arg-type]
            self._fade_target = None
            self._page_fade = None

    def _open_binding(self, token: str) -> None:
        """Jump from a mouse render button to its macro binding editor."""
        self.overview.mouse_view.set_active_button(token)
        self.navigate(_MACROS_INDEX)
        self.macros_page.select_button(token)

    # -- banner ------------------------------------------------------------
    def _show_banner(self, kind: str, text: str) -> None:
        self._banner_timer.stop()
        self._banner_layout.setContentsMargins(28, 16, 28, 0)
        self.banner.show_message(kind, text)
        if kind == "success":
            self._banner_timer.start()

    def _on_banner_closed(self) -> None:
        self._banner_timer.stop()
        self._banner_layout.setContentsMargins(0, 0, 0, 0)

    def _on_banner_timeout(self) -> None:
        if self.banner.kind == "success" and self.banner.isVisible():
            self.banner.dismiss()

    def _on_error(self, text: str) -> None:
        self._show_banner("error", text)

    # -- service signals ---------------------------------------------------
    def _apply_state(self, state: object) -> None:
        if not isinstance(state, DeviceState):
            return
        self.overview.apply_state(state)
        self.sensor_page.apply_state(state)
        self.dpi_page.apply_state(state)
        self.lighting_page.apply_state(state)
        self.macros_page.apply_state(state)
        self.about_page.apply_state(state)
        if self.banner.kind == "error" and self.banner.isVisible():
            self.banner.dismiss()

    def _apply_live_state(self, state: object) -> None:
        """Merge a background poll without discarding unsaved edits."""
        if not isinstance(state, DeviceState):
            return
        self.overview.apply_state(state)
        self.sensor_page.apply_live_state(state)
        self.dpi_page.apply_live_state(state)
        self.lighting_page.apply_live_state(state)
        self.macros_page.apply_state(state)
        self.about_page.apply_state(state)
        if self.banner.kind == "error" and self.banner.isVisible():
            self.banner.dismiss()

    def _set_connected(self, connected: bool) -> None:
        self._connected = connected
        if connected:
            self.status_pill.set_state("online", "Подключено")
        else:
            self.status_pill.set_state("offline", "Отключено")
        for page in (*self._pages, self.sensor_page, self.dpi_page):
            setter = getattr(page, "set_connected", None)
            if setter is not None:
                setter(connected)
        self._update_idle_label()

    def _set_busy(self, busy: bool) -> None:
        self._busy = busy
        self.progress.setVisible(busy)
        self.refresh_button.setEnabled(not busy)
        self.overview.set_busy(busy)
        for page in (
            self.sensor_page,
            self.dpi_page,
            self.lighting_page,
            self.macros_page,
            self.presets_page,
            self.about_page,
        ):
            page.set_busy(busy)
        if busy:
            if not self._connected:
                self.status_pill.set_state("pending", "Подключение…")
            self.busy_label.setText("Выполняется…")
        else:
            self._update_idle_label()

    def _set_busy_label(self, text: str) -> None:
        if self._busy:
            self.busy_label.setText(text)

    def _update_idle_label(self) -> None:
        if self._busy:
            return
        self.busy_label.setText("Готово" if self._connected else "Ожидание мыши")

    # -- actions -----------------------------------------------------------
    def refresh(self) -> None:
        """Ask the service to read the device state."""
        if self._busy:
            return
        self.service.refresh()

    def _on_poll_timer(self) -> None:
        if not self.isVisible() or self.isMinimized():
            return
        self._poll()

    def _poll(self) -> None:
        """Refresh device data in the background when the UI and mouse are idle."""
        if self._busy or self.service.has_pending:
            return
        if self._idle_probe() < _POLL_IDLE_GUARD_SECONDS:
            return
        self.service.poll()

    def _set_dry_run(self, enabled: bool) -> None:
        self._dry_run = enabled
        self.service.set_dry_run(enabled)
        if enabled:
            self._show_banner("warning", _DRY_RUN_TEXT)
        else:
            self._show_banner("info", "Режим dry-run выключен. Мышь переподключена для реальной записи.")

    # -- Qt events ---------------------------------------------------------
    def closeEvent(self, event: QCloseEvent) -> None:
        self._poll_timer.stop()
        self._banner_timer.stop()
        self.service.shutdown()
        super().closeEvent(event)
