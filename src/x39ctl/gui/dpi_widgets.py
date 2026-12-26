"""Widgets used by the DPI stages page."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QRadioButton,
    QSpinBox,
    QWidget,
)

from ..protocol import DPI_MAX, DPI_MIN
from .widgets import make_label, repolish, set_property


class DpiSpinBox(QSpinBox):
    """Spin box that only accepts DPI values the firmware can represent."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setRange(DPI_MIN, DPI_MAX)
        self.setSingleStep(50)
        self.setSuffix(" DPI")
        self.setKeyboardTracking(False)
        self.setAccelerated(True)
        self.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.setMinimumWidth(126)

    @staticmethod
    def snap(value: int) -> int:
        """Snap *value* to the closest valid step (50 below 16,000, 100 above)."""
        value = max(DPI_MIN, min(DPI_MAX, int(value)))
        if value <= 16000:
            return max(DPI_MIN, round(value / 50.0) * 50)
        return min(DPI_MAX, round(value / 100.0) * 100)

    def stepBy(self, steps: int) -> None:
        value = self.value()
        direction = 1 if steps > 0 else -1
        for _ in range(abs(steps)):
            if direction > 0:
                value = value + 50 if value < 16000 else value + 100
            else:
                value = value - 50 if value <= 16000 else value - 100
            value = self.snap(value)
        self.setValue(value)

    def valueFromText(self, text: str) -> int:
        digits = "".join(char for char in text if char.isdigit())
        return self.snap(int(digits)) if digits else self.value()

    def fixup(self, text: str) -> str:
        digits = "".join(char for char in text if char.isdigit())
        return str(self.snap(int(digits))) if digits else str(self.value())


class DpiStageRow(QFrame):
    """Editable row for one DPI stage."""

    changed = Signal()

    def __init__(self, stage: int, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.stage = stage
        self._editable = True
        self.setProperty("stage-row", "true")
        self.setProperty("active", "false")

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 9, 11, 9)
        layout.setSpacing(10)

        self.radio = QRadioButton(self)
        self.radio.setToolTip(f"Сделать ступень {stage} активной")
        self.radio.setCursor(Qt.CursorShape.PointingHandCursor)

        self.badge = QLabel(str(stage))
        self.badge.setProperty("role", "badge")
        self.badge.setFixedSize(30, 30)
        self.badge.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.x_spin = DpiSpinBox()
        self.x_spin.setToolTip(f"Чувствительность X ступени {stage}")
        self.link_check = QCheckBox("Связать")
        self.link_check.setToolTip("Держать X и Y одинаковыми")
        self.link_check.setCursor(Qt.CursorShape.PointingHandCursor)
        self.y_spin = DpiSpinBox()
        self.y_spin.setToolTip(f"Чувствительность Y ступени {stage}")
        self.status = make_label("", "dim")
        self.status.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.status.setMinimumWidth(104)

        layout.addWidget(self.radio)
        layout.addWidget(self.badge)
        layout.addSpacing(2)
        layout.addWidget(make_label("X", "eyebrow"))
        layout.addWidget(self.x_spin)
        layout.addSpacing(2)
        layout.addWidget(self.link_check)
        layout.addSpacing(2)
        layout.addWidget(make_label("Y", "eyebrow"))
        layout.addWidget(self.y_spin)
        layout.addStretch(1)
        layout.addWidget(self.status)

        self.x_spin.valueChanged.connect(self._on_x_changed)
        self.link_check.toggled.connect(self._on_link_toggled)
        self.y_spin.valueChanged.connect(self._on_y_changed)
        self.radio.toggled.connect(self._on_radio_toggled)

    # -- signal handlers ---------------------------------------------------
    def _on_x_changed(self, value: int) -> None:
        if self.link_check.isChecked() and self.y_spin.value() != value:
            blocked = self.y_spin.blockSignals(True)
            self.y_spin.setValue(value)
            self.y_spin.blockSignals(blocked)
        self.changed.emit()

    def _on_y_changed(self, _value: int) -> None:
        self.changed.emit()

    def _on_link_toggled(self, checked: bool) -> None:
        self.y_spin.setEnabled(self._editable and not checked)
        if checked:
            blocked = self.y_spin.blockSignals(True)
            self.y_spin.setValue(self.x_spin.value())
            self.y_spin.blockSignals(blocked)
        self.changed.emit()

    def _on_radio_toggled(self, _checked: bool) -> None:
        self.changed.emit()

    # -- public API --------------------------------------------------------
    def values(self) -> tuple[int, int, bool]:
        return (int(self.x_spin.value()), int(self.y_spin.value()), bool(self.link_check.isChecked()))

    def load(self, values: tuple[int, int, bool], *, selected: bool) -> None:
        """Load device values without emitting change signals."""
        x_dpi, y_dpi, link = values
        widgets = (self.x_spin, self.y_spin, self.link_check, self.radio)
        previous = [widget.blockSignals(True) for widget in widgets]
        try:
            self.x_spin.setSuffix(" DPI")
            self.y_spin.setSuffix(" DPI")
            self.x_spin.setSpecialValueText("")
            self.y_spin.setSpecialValueText("")
            self.x_spin.setValue(x_dpi)
            self.y_spin.setValue(y_dpi)
            self.link_check.setChecked(link)
            self.radio.setChecked(selected)
        finally:
            for widget, was_blocked in zip(widgets, previous, strict=False):
                widget.blockSignals(was_blocked)
        self.y_spin.setEnabled(self._editable and not link)

    def set_empty(self) -> None:
        """Show placeholders when no device is connected."""
        widgets = (self.x_spin, self.y_spin, self.link_check, self.radio)
        previous = [widget.blockSignals(True) for widget in widgets]
        try:
            self.x_spin.setSuffix("")
            self.y_spin.setSuffix("")
            self.x_spin.setSpecialValueText("-")
            self.y_spin.setSpecialValueText("-")
            self.x_spin.setValue(DPI_MIN)
            self.y_spin.setValue(DPI_MIN)
            self.link_check.setChecked(False)
            self.radio.setChecked(False)
        finally:
            for widget, was_blocked in zip(widgets, previous, strict=False):
                widget.blockSignals(was_blocked)
        self.y_spin.setEnabled(False)

    def set_editable(self, editable: bool) -> None:
        self._editable = editable
        self.radio.setEnabled(editable)
        self.x_spin.setEnabled(editable)
        self.link_check.setEnabled(editable)
        self.y_spin.setEnabled(editable and not self.link_check.isChecked())

    def set_status(self, text: str, kind: str = "dim") -> None:
        self.status.setText(text)
        if self.status.property("role") != kind:
            self.status.setProperty("role", kind)
            repolish(self.status)

    def set_active_highlight(self, active: bool) -> None:
        set_property(self, "active", "true" if active else "false")
