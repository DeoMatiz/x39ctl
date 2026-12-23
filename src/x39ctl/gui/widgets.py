"""Reusable widgets for the x39ctl GUI."""

from __future__ import annotations

from typing import ClassVar

from PySide6.QtCore import (
    QEasingCurve,
    QPointF,
    QPropertyAnimation,
    QRectF,
    QSize,
    Qt,
    QTimer,
    QVariantAnimation,
    Signal,
)
from PySide6.QtGui import QColor, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import (
    QAbstractButton,
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from . import theme
from .painters import animations_enabled, color_dot_icon


def repolish(widget: QWidget) -> None:
    """Re-evaluate stylesheet selectors after a dynamic property changed."""
    style = widget.style()
    if style is not None:
        style.unpolish(widget)
        style.polish(widget)
    widget.update()


def escape_mnemonic(text: str) -> str:
    """Escape ``&`` so Qt shows it literally instead of as a mnemonic marker."""
    return text.replace("&", "&&")


def set_property(widget: QWidget, name: str, value: object) -> None:
    widget.setProperty(name, value)
    repolish(widget)


def make_label(
    text: str = "",
    role: str | None = None,
    *,
    parent: QWidget | None = None,
    wrap: bool = False,
) -> QLabel:
    label = QLabel(text, parent)
    if role:
        label.setProperty("role", role)
    if wrap:
        label.setWordWrap(True)
    return label


def make_action(
    text: str,
    *,
    tooltip: str | None = None,
    parent: QWidget | None = None,
) -> ActionButton:
    """A primary button that can flash a success confirmation."""
    return ActionButton(text, tooltip=tooltip, parent=parent)


def make_button(
    text: str,
    *,
    variant: str | None = None,
    tooltip: str | None = None,
    parent: QWidget | None = None,
) -> QPushButton:
    button = QPushButton(escape_mnemonic(text), parent)
    if variant:
        button.setProperty("variant", variant)
    if tooltip:
        button.setToolTip(tooltip)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    return button


class ActionButton(QPushButton):
    """Primary action button that confirms a successful write in place."""

    def __init__(
        self,
        text: str,
        *,
        tooltip: str | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(escape_mnemonic(text), parent)
        self._base_text = text
        self.setProperty("variant", "primary")
        if tooltip:
            self.setToolTip(tooltip)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._reset_timer = QTimer(self)
        self._reset_timer.setSingleShot(True)
        self._reset_timer.setInterval(2200)
        self._reset_timer.timeout.connect(self.reset_feedback)

    def flash_success(self, text: str = "Applied") -> None:
        """Briefly morph into a success state after a verified write."""
        self.setText(escape_mnemonic(f"\u2713 {text}"))
        set_property(self, "state", "success")
        self._reset_timer.start()

    def reset_feedback(self) -> None:
        self._reset_timer.stop()
        self.setText(escape_mnemonic(self._base_text))
        set_property(self, "state", "")


class ToggleSwitch(QAbstractButton):
    """Small animated on/off switch used for settings."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(52, 28)
        self._position = 0.0
        self._animation = QVariantAnimation(self)
        self._animation.setDuration(170)
        self._animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._animation.valueChanged.connect(self._on_step)
        self.toggled.connect(self._animate)

    def sizeHint(self) -> QSize:
        return QSize(52, 28)

    def _animate(self, checked: bool) -> None:
        target = 1.0 if checked else 0.0
        self._animation.stop()
        if not animations_enabled():
            self._position = target
            self.update()
            return
        self._animation.setStartValue(self._position)
        self._animation.setEndValue(target)
        self._animation.start()

    def _on_step(self, value: float) -> None:
        self._position = float(value)
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect()).adjusted(1.0, 3.0, -1.0, -3.0)
        radius = rect.height() / 2.0
        on = self._position
        track = QColor(theme.ACCENT).darker(100 + int(30 * (1.0 - on)))
        if not self.isEnabled():
            track = QColor("#2A3550")
        elif on < 0.5:
            track = QColor("#22314E")
        if on > 0.02 and self.isEnabled():
            glow = QColor(theme.ACCENT)
            glow.setAlphaF(0.22 * on)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(glow)
            painter.drawRoundedRect(rect.adjusted(-2, -2, 2, 2), radius + 2, radius + 2)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(track)
        painter.drawRoundedRect(rect, radius, radius)

        knob_diameter = rect.height() - 6.0
        travel = rect.width() - knob_diameter - 6.0
        knob_x = rect.left() + 3.0 + travel * on
        knob = QRectF(knob_x, rect.top() + 3.0, knob_diameter, knob_diameter)
        painter.setBrush(QColor(theme.TEXT if self.isEnabled() else "#7A88A6"))
        painter.drawEllipse(knob)
        painter.end()


class Card(QFrame):
    """A rounded panel with the standard card styling."""

    def __init__(self, parent: QWidget | None = None, *, soft: bool = False) -> None:
        super().__init__(parent)
        self.setProperty("card", "soft" if soft else "true")


class Divider(QFrame):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setProperty("separator", True)
        self.setFixedHeight(1)


class PageHeader(QWidget):
    """Title, description and right-aligned primary actions."""

    def __init__(self, title: str, subtitle: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)

        text_column = QVBoxLayout()
        text_column.setContentsMargins(0, 0, 0, 0)
        text_column.setSpacing(4)
        self.title_label = make_label(title, "h1")
        self.subtitle_label = make_label(subtitle, "muted", wrap=True)
        text_column.addWidget(self.title_label)
        text_column.addWidget(self.subtitle_label)
        layout.addLayout(text_column, 1)

        self.action_layout = QHBoxLayout()
        self.action_layout.setContentsMargins(0, 0, 0, 0)
        self.action_layout.setSpacing(8)
        layout.addLayout(self.action_layout)
        layout.setAlignment(self.action_layout, Qt.AlignmentFlag.AlignTop)

    def add_action(self, widget: QWidget) -> None:
        self.action_layout.addWidget(widget)


class StatusPill(QFrame):
    """Coloured connection indicator shown in the sidebar."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setProperty("status-pill", True)
        self.setProperty("online", "")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(11, 9, 12, 9)
        layout.setSpacing(9)
        self.dot = QLabel()
        self.dot.setFixedSize(10, 10)
        self.text = make_label("Connecting...", "muted")
        self.text.setStyleSheet("font-size: 12px; font-weight: 700;")
        layout.addWidget(self.dot)
        layout.addWidget(self.text, 1)
        self._apply_dot(theme.YELLOW)

    def _apply_dot(self, color: str) -> None:
        self.dot.setStyleSheet(f"background: {color}; border-radius: 5px;")

    def set_state(self, state: str, text: str) -> None:
        """*state* is ``online``, ``offline`` or ``pending``."""
        online = {"online": "true", "offline": "false"}.get(state, "")
        set_property(self, "online", online)
        self._apply_dot({"online": theme.GREEN, "offline": theme.RED}.get(state, theme.YELLOW))
        self.text.setText(text)


class StatusTag(QLabel):
    """Non-interactive state pill: a short label tinted by a semantic kind."""

    KINDS: tuple[str, ...] = ("neutral", "accent", "success", "warning", "danger")

    def __init__(
        self,
        text: str = "",
        kind: str = "neutral",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(text, parent)
        self.setProperty("role", "status-tag")
        self.setProperty("kind", "neutral")
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        self.set_state(text, kind)

    def set_state(self, text: str, kind: str) -> None:
        """Show *text* styled for *kind* (neutral/accent/success/warning/danger)."""
        if kind not in self.KINDS:
            raise ValueError(f"unknown status tag kind: {kind!r}")
        self.setText(text)
        if self.property("kind") != kind:
            set_property(self, "kind", kind)


class BannerIcon(QWidget):
    """Painted status badge for :class:`InfoBanner` (check, exclamation or info mark)."""

    _COLORS: ClassVar[dict[str, str]] = {
        "error": theme.RED,
        "warning": theme.YELLOW,
        "success": theme.GREEN,
        "info": theme.ACCENT,
    }

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(22, 22)
        self._kind = "info"

    @property
    def kind(self) -> str:
        return self._kind

    def set_kind(self, kind: str) -> None:
        self._kind = kind if kind in self._COLORS else "info"
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        color = QColor(self._COLORS.get(self._kind, theme.ACCENT))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color)
        painter.drawEllipse(QRectF(0.5, 0.5, 21.0, 21.0))

        ink = QColor("#08101F")
        pen = QPen(ink, 2.2)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(ink)
        if self._kind == "success":
            painter.drawLine(QPointF(6.2, 11.3), QPointF(9.6, 14.7))
            painter.drawLine(QPointF(9.6, 14.7), QPointF(15.8, 7.8))
        elif self._kind in ("warning", "error"):
            painter.drawLine(QPointF(11.0, 5.8), QPointF(11.0, 12.4))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(QRectF(9.7, 14.4, 2.6, 2.6))
        else:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(QRectF(9.7, 5.2, 2.6, 2.6))
            painter.setPen(pen)
            painter.drawLine(QPointF(11.0, 9.9), QPointF(11.0, 16.2))
        painter.end()


class InfoBanner(QFrame):
    """Dismissible message strip above the pages."""

    closed = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setProperty("banner", True)
        self.setProperty("kind", "info")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 10, 8, 10)
        layout.setSpacing(12)

        self.icon = BannerIcon()
        self.message = make_label("", "muted", wrap=True)
        self.message.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.close_button = make_button("Dismiss", variant="ghost")
        self.close_button.clicked.connect(self.dismiss)

        layout.addWidget(self.icon, 0, Qt.AlignmentFlag.AlignTop)
        layout.addWidget(self.message, 1)
        layout.addWidget(self.close_button, 0, Qt.AlignmentFlag.AlignTop)
        self._kind = "info"
        self._fade: QPropertyAnimation | None = None
        self._effect: QGraphicsOpacityEffect | None = None

    @property
    def kind(self) -> str:
        return self._kind

    def show_message(self, kind: str, text: str) -> None:
        self._kind = kind
        self.icon.set_kind(kind)
        self.message.setText(text)
        set_property(self, "kind", kind)
        self.show()
        self._animate_in()

    def _animate_in(self) -> None:
        if not animations_enabled():
            return
        if self._fade is not None:
            self._fade.stop()
        effect = QGraphicsOpacityEffect(self)
        self._effect = effect
        self.setGraphicsEffect(effect)
        animation = QPropertyAnimation(effect, b"opacity", self)
        animation.setDuration(160)
        animation.setStartValue(0.0)
        animation.setEndValue(1.0)
        animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        animation.finished.connect(self._finish_fade)
        self._fade = animation
        animation.start()

    def _finish_fade(self) -> None:
        if self._effect is not None:
            self.setGraphicsEffect(None)  # type: ignore[arg-type]
            self._effect = None
        self._fade = None

    def dismiss(self) -> None:
        if self._fade is not None:
            self._fade.stop()
            self._fade = None
        if self._effect is not None:
            self.setGraphicsEffect(None)  # type: ignore[arg-type]
            self._effect = None
        self.hide()
        self.closed.emit()


class StatTile(Card):
    """One headline number on the overview page."""

    def __init__(self, eyebrow: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 15, 18, 15)
        layout.setSpacing(5)
        self.eyebrow = make_label(eyebrow.upper(), "eyebrow")
        self.value = make_label("-", "stat")
        self.value.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.caption = make_label("Waiting for device", "dim")
        self.caption.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        layout.addWidget(self.eyebrow)
        layout.addWidget(self.value)
        layout.addWidget(self.caption)
        self.setMinimumHeight(112)

    def set(self, value: str, caption: str = "", eyebrow: str | None = None) -> None:
        if eyebrow is not None:
            self.eyebrow.setText(eyebrow.upper())
        self.value.setText(value)
        self.value.setToolTip(value)
        if len(value) > 13:
            self.value.setStyleSheet("font-size: 21px; font-weight: 800;")
        elif len(value) > 9:
            self.value.setStyleSheet("font-size: 25px; font-weight: 800;")
        else:
            self.value.setStyleSheet("")
        self.caption.setText(caption)
        self.caption.setToolTip(caption)


class ProfileChip(QPushButton):
    """Checkable profile selector with a coloured dot."""

    def __init__(self, profile: int, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.profile = profile
        self._color: tuple[int, int, int] = (255, 255, 255)
        self._effect = ""
        self._active = False
        self.setCheckable(True)
        self.setProperty("chip", True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setIconSize(QSize(12, 12))
        self._refresh()

    def set_info(self, color: tuple[int, int, int], effect: str, *, active: bool) -> None:
        self._color = color
        self._effect = effect
        self._active = active
        self._refresh()

    def _refresh(self) -> None:
        self.setText(f"Profile {self.profile + 1}")
        self.setIcon(color_dot_icon(self._color))
        self.setProperty("onboard", "true" if self._active else "false")
        hex_color = "#{:02X}{:02X}{:02X}".format(*self._color)
        suffix = " · onboard active" if self._active else ""
        self.setToolTip(f"Profile {self.profile + 1}: {self._effect} ({hex_color}){suffix}")


class SwatchRow(QWidget):
    """Row of round quick-pick colour buttons."""

    colorSelected = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(7)
        self._buttons: dict[str, QPushButton] = {}
        for hex_color in theme.PALETTE:
            button = QPushButton(self)
            button.setFixedSize(22, 22)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setToolTip(hex_color)
            button.clicked.connect(lambda _checked=False, value=hex_color: self.colorSelected.emit(value))
            self._buttons[hex_color.upper()] = button
            layout.addWidget(button)
        layout.addStretch(1)
        self._selected = ""
        self.set_selected("#01FFFF")

    def set_selected(self, hex_color: str) -> None:
        self._selected = hex_color.upper()
        for value, button in self._buttons.items():
            selected = value == self._selected
            border = "2px solid #FFFFFF" if selected else "2px solid rgba(255,255,255,0.14)"
            button.setStyleSheet(
                f"QPushButton {{ background: {value}; border: {border}; border-radius: 11px; padding: 0; }}"
                f"QPushButton:hover {{ border: 2px solid {theme.TEXT}; }}"
            )


class LevelSlider(QWidget):
    """Labelled 0..9 slider for brightness or effect speed."""

    valueChanged = Signal(int)

    def __init__(self, title: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        self.title = make_label(title, "h3")
        self.title.setStyleSheet("font-size: 13px;")
        self.value_label = make_label("5 / 9", "mono")
        self.value_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        top.addWidget(self.title)
        top.addStretch(1)
        top.addWidget(self.value_label)

        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(0, 9)
        self.slider.setSingleStep(1)
        self.slider.setPageStep(1)
        self.slider.setCursor(Qt.CursorShape.PointingHandCursor)
        self.slider.valueChanged.connect(self._on_value)

        self.hint = make_label("", "dim", wrap=True)
        self.hint.hide()

        layout.addLayout(top)
        layout.addWidget(self.slider)
        layout.addWidget(self.hint)
        self._available = True

    def _on_value(self, value: int) -> None:
        self._update_text(value)
        self.valueChanged.emit(value)

    def _update_text(self, value: int) -> None:
        if self._available:
            self.value_label.setText(f"{value} / 9")
            self.value_label.setStyleSheet("")
        else:
            self.value_label.setText("Not used")
            self.value_label.setStyleSheet(f"color: {theme.DIM};")

    def value(self) -> int:
        return int(self.slider.value())

    def set_value(self, value: int) -> None:
        blocked = self.slider.blockSignals(True)
        self.slider.setValue(max(0, min(9, int(value))))
        self.slider.blockSignals(blocked)
        self._update_text(self.slider.value())

    def set_available(self, available: bool, hint: str = "") -> None:
        self._available = available
        self.slider.setEnabled(available)
        self.title.setEnabled(available)
        self.value_label.setEnabled(available)
        if available:
            self.hint.hide()
        else:
            self.hint.setText(hint)
            self.hint.setVisible(bool(hint))
        self._update_text(self.slider.value())
