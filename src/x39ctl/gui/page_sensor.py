"""Main screen: mouse photo, DPI levels and polling rate."""

from __future__ import annotations

import math

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QHBoxLayout,
    QPushButton,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ..device import Mouse
from .device_view import DeviceView
from .service import DeviceService, DeviceState, read_state
from .widgets import Card, make_action, make_button, make_label

_MIN, _MAX, _STEPS = 50, 32000, 1000


def snap_dpi(value: float) -> int:
    """Round to a value the firmware accepts (step 50, above 16000 step 100)."""
    step = 50 if value <= 16000 else 100
    return int(min(_MAX, max(_MIN, round(value / step) * step)))


def _to_position(dpi: int) -> int:
    return round(math.log(dpi / _MIN) / math.log(_MAX / _MIN) * _STEPS)


def _to_dpi(position: int) -> int:
    return snap_dpi(_MIN * (_MAX / _MIN) ** (position / _STEPS))


class SensorPage(QWidget):
    """Compact DPI editor for the five stages of the active profile."""

    message = Signal(str, str)
    advancedRequested = Signal()

    def __init__(self, service: DeviceService, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.service = service
        self._connected = False
        self._busy = False
        self._profile: int | None = None
        self._loaded: list[tuple[int, int, bool]] = []
        self._values: list[tuple[int, int, bool]] = []
        self._loaded_active: int | None = None
        self._active: int | None = None

        outer = QHBoxLayout(self)
        outer.setContentsMargins(24, 24, 24, 24)
        outer.setSpacing(18)
        self.device_view = DeviceView()
        outer.addWidget(self.device_view, 5)
        right = QVBoxLayout()
        right.setSpacing(18)
        outer.addLayout(right, 4)

        dpi_card = Card()
        layout = QVBoxLayout(dpi_card)
        layout.setContentsMargins(24, 22, 24, 22)
        layout.setSpacing(16)
        head = QHBoxLayout()
        head.addWidget(make_label("Уровни DPI", "h2"))
        head.addStretch(1)
        self.profile_label = make_label("", "dim")
        head.addWidget(self.profile_label)
        layout.addLayout(head)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.stage_buttons: list[QPushButton] = []
        group = QButtonGroup(self)
        for stage in range(1, 6):
            button = QPushButton("—")
            button.setCheckable(True)
            button.setProperty("level", True)
            button.setToolTip(f"Ступень {stage}")
            button.clicked.connect(lambda _checked=False, s=stage: self._select(s))
            group.addButton(button)
            self.stage_buttons.append(button)
            row.addWidget(button, 1)
        layout.addLayout(row)
        self.spin = QSpinBox()
        self.spin.setRange(_MIN, _MAX)
        self.spin.setSingleStep(50)
        self.spin.setSuffix(" DPI")
        self.spin.setKeyboardTracking(False)
        self.spin.valueChanged.connect(self._set_dpi)
        layout.addWidget(self.spin, 0, Qt.AlignmentFlag.AlignLeft)
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setObjectName("DpiSlider")
        self.slider.setRange(0, _STEPS)
        self.slider.valueChanged.connect(lambda position: self._set_dpi(_to_dpi(position)))
        layout.addWidget(self.slider)
        self.advanced_button = make_button("Раздельные X / Y…", variant="ghost")
        self.advanced_button.clicked.connect(self.advancedRequested)
        layout.addWidget(self.advanced_button, 0, Qt.AlignmentFlag.AlignLeft)
        right.addWidget(dpi_card)

        poll_card = Card()
        poll = QVBoxLayout(poll_card)
        poll.setContentsMargins(24, 22, 24, 22)
        poll.setSpacing(12)
        poll.addWidget(make_label("Частота опроса", "h2"))
        rates = QHBoxLayout()
        rates.setSpacing(6)
        for rate in (125, 250, 500, 1000):
            button = QPushButton(f"{rate} Гц")
            button.setProperty("chip", True)
            button.setEnabled(False)
            rates.addWidget(button, 1)
        poll.addLayout(rates)
        poll.addWidget(make_label("Пока недоступно: в x39ctl ещё нет этой команды.", "dim", wrap=True))
        right.addWidget(poll_card)
        right.addStretch(1)

        actions = QHBoxLayout()
        actions.setSpacing(14)
        self.reset_button = make_button("Сбросить", tooltip="Отменить несохранённые изменения")
        self.reset_button.clicked.connect(self.reset)
        self.apply_button = make_action("Применить", tooltip="Записать DPI в мышь и проверить")
        self.apply_button.clicked.connect(self.apply)
        actions.addWidget(self.reset_button, 1)
        actions.addWidget(self.apply_button, 1)
        right.addLayout(actions)
        self._render()

    # -- state -------------------------------------------------------------
    @property
    def dirty(self) -> bool:
        return self._values != self._loaded or self._active != self._loaded_active

    def apply_state(self, state: DeviceState) -> None:
        info = state.dpi
        self._connected = True
        self._profile = info.profile
        self._loaded = [(s.x_dpi, s.y_dpi, bool(s.link)) for s in info.stages]
        self._values = list(self._loaded)
        self._loaded_active = self._active = info.active_stage
        self._render()

    def apply_live_state(self, state: DeviceState) -> None:
        """Follow the mouse unless that would discard unsaved edits."""
        if not self.dirty or state.dpi.profile != self._profile:
            self.apply_state(state)

    def set_connected(self, connected: bool) -> None:
        self._connected = connected
        if not connected:
            self._profile = None
            self._loaded, self._values = [], []
            self._loaded_active = self._active = None
        self._render()

    def set_busy(self, busy: bool) -> None:
        self._busy = busy
        self._render()

    def reset(self) -> None:
        self._values = list(self._loaded)
        self._active = self._loaded_active
        self._render()

    # -- editing -----------------------------------------------------------
    def _select(self, stage: int) -> None:
        self._active = stage
        self._render()

    def _set_dpi(self, value: int) -> None:
        if self._active is None or not self._values:
            return
        dpi = snap_dpi(value)
        if self._values[self._active - 1][0] != dpi:
            self._values[self._active - 1] = (dpi, dpi, self._values[self._active - 1][2])
        self._render()

    def _render(self) -> None:
        enabled = self._connected and not self._busy and bool(self._values)
        for index, button in enumerate(self.stage_buttons):
            button.setText(str(self._values[index][0]) if self._values else "—")
            button.setEnabled(enabled)
            group = button.group()
            group.setExclusive(False)
            button.setChecked(self._active == index + 1)
            group.setExclusive(True)
        current = self._values[self._active - 1][0] if self._values and self._active else _MIN
        for widget, value in ((self.spin, current), (self.slider, _to_position(current))):
            # While dragging, the slider must not be snapped back under the cursor.
            if widget is self.slider and self.slider.isSliderDown():
                continue
            widget.blockSignals(True)
            widget.setValue(value)
            widget.blockSignals(False)
        self.spin.setEnabled(enabled and self._active is not None)
        self.slider.setEnabled(enabled and self._active is not None)
        self.profile_label.setText(
            "Мышь не подключена" if self._profile is None else f"Профиль {self._profile + 1}"
        )
        self.apply_button.setEnabled(enabled and self.dirty)
        self.reset_button.setEnabled(enabled and self.dirty)

    # -- actions -----------------------------------------------------------
    def apply(self) -> None:
        if not self._connected or self._busy or self._profile is None or not self.dirty:
            return
        profile = self._profile
        changes = [
            (stage, new)
            for stage, (old, new) in enumerate(zip(self._loaded, self._values, strict=True), 1)
            if old != new
        ]
        active = self._active if self._active != self._loaded_active else None

        def work(mouse: Mouse) -> DeviceState:
            for stage, (x_dpi, y_dpi, link) in changes:
                mouse.dpi.set_stage(stage, x_dpi, y_dpi, link=link, profile=profile)
            if active is not None:
                mouse.dpi.set_active_stage(active, profile=profile)
            return read_state(mouse)

        def done(result: object) -> None:
            if not isinstance(result, DeviceState):
                return
            self.service.publish(result)
            self.apply_button.flash_success("Готово")
            self.message.emit("success", "Настройки DPI записаны и проверены.")

        self.service.run(work, done, label="Запись DPI…")
