"""Reusable widgets for the x39ctl GUI."""

from __future__ import annotations

import math
from typing import ClassVar

from PySide6.QtCore import (
    QEasingCurve,
    QEvent,
    QPointF,
    QPropertyAnimation,
    QRectF,
    QSize,
    Qt,
    QTimer,
    QVariantAnimation,
    Signal,
)
from PySide6.QtGui import QBrush, QColor, QEnterEvent, QFont, QLinearGradient, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import (
    QAbstractButton,
    QButtonGroup,
    QFrame,
    QGraphicsOpacityEffect,
    QGridLayout,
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
    """Primary action button that morphs into a spinner and a success check.

    Mirrors the reference action button: pressing it folds the label away into
    a circle while a spinner turns, the circle then turns mint, pops slightly,
    draws a check mark with an inner pulse ring and widens back to the label.
    """

    _HOLD_MS = 950
    _INSET = 3.5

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
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setSizePolicy(QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Fixed)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)

        self._state = "idle"
        self._full_width: float | None = None
        self._hovered = False
        self._pressed = False
        self._spin_angle = 0.0
        self._check_progress = 0.0
        self._ring_progress = 1.0
        self._pop = 0.0
        self._label_alpha = 1.0
        self._width_anim: QVariantAnimation | None = None
        self._effect_anims: list[QVariantAnimation] = []

        self._spin_timer = QTimer(self)
        self._spin_timer.setInterval(16)
        self._spin_timer.timeout.connect(self._spin_step)
        self._hold_timer = QTimer(self)
        self._hold_timer.setSingleShot(True)
        self._hold_timer.setInterval(self._HOLD_MS)
        self._hold_timer.timeout.connect(self._expand_back)
        self._ring_timer = QTimer(self)
        self._ring_timer.setSingleShot(True)
        self._ring_timer.setInterval(90)
        self._ring_timer.timeout.connect(self._start_ring)

    # -- public API --------------------------------------------------------
    @property
    def state(self) -> str:
        """``idle``, ``busy``, ``success`` or the transient morph phases."""
        return self._state

    @property
    def is_busy(self) -> bool:
        return self._state in ("busy", "success-pending")

    def _base_width(self) -> int:
        plain = escape_mnemonic(self._base_text).replace("&&", "&")
        return max(52, self.fontMetrics().horizontalAdvance(plain) + 50)

    def sizeHint(self) -> QSize:
        return QSize(self._base_width(), 44)

    def minimumSizeHint(self) -> QSize:
        return QSize(44, 44)

    def set_busy(self, busy: bool) -> None:
        """Show (or stop showing) the rotating spinner while work runs."""
        if busy:
            if self._state in ("busy", "success", "success-pending"):
                return
            self._hold_timer.stop()
            self._ring_timer.stop()
            self._state = "busy"
            self._pressed = False
            if animations_enabled():
                self._spin_angle = 0.0
                self._spin_timer.start()
            self._begin_shrink(self._noop)
            self.update()
        else:
            self.clear_busy()

    def clear_busy(self) -> None:
        """Leave the busy state without a success confirmation (on failure)."""
        if self._state != "busy":
            return
        self._spin_timer.stop()
        self._expand_to_idle()

    def flash_success(self, text: str = "Готово") -> None:
        """Morph into a mint check mark, then widen back to the base label."""
        self._hold_timer.stop()
        self._ring_timer.stop()
        self.setText(escape_mnemonic(f"\u2713 {text}"))
        set_property(self, "state", "success")
        self._pressed = False
        if self._state == "busy":
            self._spin_timer.stop()
            self._stop_width_animation()
            self._set_width_value(float(self.height()))
            self._begin_success()
        elif self._state == "idle":
            self._state = "success-pending"
            self._begin_shrink(self._begin_success)
        else:
            self._begin_success()
        self.update()

    def reset_feedback(self) -> None:
        self._hold_timer.stop()
        self._ring_timer.stop()
        self._spin_timer.stop()
        self._stop_width_animation()
        self._stop_effect_anims()
        self.setText(escape_mnemonic(self._base_text))
        set_property(self, "state", "")
        self._state = "idle"
        self._full_width = None
        self._check_progress = 0.0
        self._ring_progress = 1.0
        self._pop = 0.0
        self._label_alpha = 1.0
        self.setMinimumWidth(0)
        self.setMaximumWidth(16777215)
        self.updateGeometry()
        self.update()

    # -- width morphing ----------------------------------------------------
    def _noop(self) -> None:
        pass

    def _stop_width_animation(self) -> None:
        if self._width_anim is not None:
            self._width_anim.stop()
            self._width_anim = None

    def _stop_effect_anims(self) -> None:
        for animation in self._effect_anims:
            animation.stop()
        self._effect_anims.clear()

    def _set_width_value(self, value: float) -> None:
        self.setFixedWidth(max(1, round(value)))

    def _begin_shrink(self, after) -> None:  # type: ignore[no-untyped-def]
        if self._full_width is None:
            self._full_width = float(max(self.width(), self._base_width()))
        target = float(self.height())
        self._stop_width_animation()
        if not animations_enabled():
            self._label_alpha = 0.0
            self._set_width_value(target)
            after()
            return
        start = float(max(self.width(), int(target)))
        animation = QVariantAnimation(self)
        animation.setStartValue(start)
        animation.setEndValue(target)
        animation.setDuration(240)
        animation.setEasingCurve(QEasingCurve(QEasingCurve.Type.InOutCubic))

        def step(value: float) -> None:
            self._set_width_value(value)
            full = self._full_width or value
            span = max(1.0, full - target)
            self._label_alpha = max(0.0, min(1.0, (value - target) / span))
            self.update()

        animation.valueChanged.connect(lambda value: step(float(value)))
        animation.finished.connect(after)
        self._width_anim = animation
        animation.start()

    def _run_effect_anim(self, start: float, end: float, ms: int, easing, step) -> None:  # type: ignore[no-untyped-def]
        animation = QVariantAnimation(self)
        animation.setStartValue(start)
        animation.setEndValue(end)
        animation.setDuration(ms)
        animation.setEasingCurve(easing)
        animation.valueChanged.connect(lambda value: step(float(value)))
        animation.finished.connect(
            lambda: self._effect_anims.remove(animation) if animation in self._effect_anims else None
        )
        self._effect_anims.append(animation)
        animation.start()

    def _begin_success(self) -> None:
        self._state = "success"
        self._spin_timer.stop()
        self._label_alpha = 0.0
        self._check_progress = 0.0
        self._ring_progress = 1.0
        self._pop = 0.0
        self._stop_effect_anims()
        if animations_enabled():
            self._run_effect_anim(
                0.0,
                1.0,
                300,
                QEasingCurve(QEasingCurve.Type.OutCubic),
                self._set_check_progress,
            )
            pop = QVariantAnimation(self)
            pop.setDuration(520)
            pop.setKeyValueAt(0.0, 0.0)
            pop.setKeyValueAt(0.32, 1.0)
            pop.setKeyValueAt(1.0, 0.0)
            pop.valueChanged.connect(lambda value: self._set_pop(float(value)))
            pop.finished.connect(
                lambda: self._effect_anims.remove(pop) if pop in self._effect_anims else None
            )
            self._effect_anims.append(pop)
            pop.start()
            self._ring_timer.start()
        else:
            self._check_progress = 1.0
        self._hold_timer.start()
        self.update()

    def _set_check_progress(self, value: float) -> None:
        self._check_progress = max(0.0, min(1.0, value))
        self.update()

    def _set_pop(self, value: float) -> None:
        self._pop = max(0.0, min(1.0, value))
        self.update()

    def _start_ring(self) -> None:
        if self._state != "success":
            return
        if not animations_enabled():
            self._ring_progress = 1.0
            return
        self._run_effect_anim(
            0.0,
            1.0,
            680,
            QEasingCurve(QEasingCurve.Type.OutCubic),
            self._set_ring_progress,
        )

    def _set_ring_progress(self, value: float) -> None:
        self._ring_progress = max(0.0, min(1.0, value))
        self.update()

    def _expand_back(self) -> None:
        if self._state != "success":
            return
        self._ring_timer.stop()
        self._stop_effect_anims()
        self.setText(escape_mnemonic(self._base_text))
        set_property(self, "state", "")
        self._state = "expanding"
        self._expand_to_idle()

    def _expand_to_idle(self) -> None:
        self._stop_width_animation()
        full = self._full_width if self._full_width is not None else float(self._base_width())
        start = float(self.width())
        if not animations_enabled() or start >= full - 1.0:
            self._set_width_value(full)
            self._finish_idle()
            return
        animation = QVariantAnimation(self)
        animation.setStartValue(start)
        animation.setEndValue(full)
        animation.setDuration(380)
        animation.setEasingCurve(QEasingCurve(QEasingCurve.Type.OutCubic))

        def step(value: float) -> None:
            self._set_width_value(value)
            span = max(1.0, full - start)
            settled = max(0.0, min(1.0, (value - start) / span))
            self._label_alpha = max(0.0, min(1.0, (settled - 0.35) / 0.45))
            self.update()

        animation.valueChanged.connect(lambda value: step(float(value)))
        animation.finished.connect(self._finish_idle)
        self._width_anim = animation
        animation.start()

    def _finish_idle(self) -> None:
        self._state = "idle"
        self._full_width = None
        self._label_alpha = 1.0
        self._check_progress = 0.0
        self._ring_progress = 1.0
        self._pop = 0.0
        self.setMinimumWidth(0)
        self.setMaximumWidth(16777215)
        self.updateGeometry()
        self.update()

    def _spin_step(self) -> None:
        if self._state != "busy":
            self._spin_timer.stop()
            return
        self._spin_angle = (self._spin_angle + 9.0) % 360.0
        self.update()

    # -- events ------------------------------------------------------------
    def enterEvent(self, event: QEnterEvent) -> None:
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event: QEvent) -> None:
        self._hovered = False
        self._pressed = False
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        self._pressed = True
        self.update()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        self._pressed = False
        self.update()
        super().mouseReleaseEvent(event)

    # -- painting ----------------------------------------------------------
    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        width = float(self.width())
        height = float(self.height())
        inset = self._INSET
        rect = QRectF(inset, inset, max(1.0, width - 2 * inset), max(1.0, height - 2 * inset))
        radius = rect.height() / 2.0
        state = self._state
        enabled = self.isEnabled()

        if state == "success":
            background = QColor(theme.GREEN)
            border = QColor(theme.GREEN)
            foreground = QColor(theme.ON_ACCENT)
        elif state in ("busy", "success-pending"):
            background = QColor(theme.ACCENT)
            border = QColor(theme.ACCENT_HOVER)
            foreground = QColor(theme.ON_ACCENT)
        elif not enabled:
            background = QColor(theme.DISABLED_BTN_BG)
            border = QColor(theme.DISABLED_BTN_BG)
            foreground = QColor("#8A8894")
        elif self._pressed:
            background = QColor(theme.ACCENT_PRESSED)
            border = QColor(theme.ACCENT_PRESSED)
            foreground = QColor(theme.ON_ACCENT)
        elif self._hovered:
            background = QColor(theme.ACCENT_HOVER)
            border = QColor(theme.ACCENT_HOVER)
            foreground = QColor(theme.ON_ACCENT)
        else:
            background = QColor(theme.ACCENT)
            border = QColor(theme.ACCENT_HOVER)
            foreground = QColor(theme.ON_ACCENT)

        # Gentle spring pop while the success check appears.
        scale = 1.0
        if state == "success" and animations_enabled():
            scale = 1.0 + 0.07 * self._pop

        painter.save()
        if scale != 1.0:
            center = rect.center()
            painter.translate(center)
            painter.scale(scale, scale)
            painter.translate(-center)

        # Soft halo on hover keeps the pill feeling raised.
        if state == "idle" and enabled and self._hovered:
            halo = QColor(theme.ACCENT)
            halo.setAlphaF(0.16)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(halo)
            painter.drawRoundedRect(rect.adjusted(-2.0, -2.0, 2.0, 2.0), radius + 2.0, radius + 2.0)

        painter.setPen(QPen(border, 1.0))
        painter.setBrush(QBrush(background))
        painter.drawRoundedRect(rect, radius, radius)

        # Inner pulse ring on success.
        if state == "success" and self._ring_progress < 1.0:
            ring = QColor(theme.GREEN)
            ring.setAlphaF(0.65 * (1.0 - self._ring_progress))
            spread = 2.5 * self._ring_progress
            ring_rect = rect.adjusted(spread, spread, -spread, -spread)
            painter.setPen(QPen(ring, 2.0))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(ring_rect, max(1.0, radius - spread), max(1.0, radius - spread))

        if state == "busy" or state == "success-pending":
            self._paint_spinner(painter, rect.center())
        elif state == "success":
            self._paint_check(painter, rect.center())
        elif self._label_alpha > 0.02:
            painter.setOpacity(self._label_alpha)
            font = QFont(self.font())
            font.setPixelSize(13)
            font.setWeight(QFont.Weight.Bold)
            painter.setFont(font)
            painter.setPen(foreground)
            text = self.text().replace("&&", "&")
            metrics = painter.fontMetrics()
            text = metrics.elidedText(text, Qt.TextElideMode.ElideRight, int(width - 24))
            shift = 1.0 if (self._pressed and state == "idle") else 0.0
            painter.drawText(rect.translated(0.0, shift), Qt.AlignmentFlag.AlignCenter, text)

        if self.hasFocus():
            painter.setOpacity(1.0)
            focus_color = QColor(theme.ON_ACCENT)
            focus_color.setAlphaF(0.85)
            painter.setPen(QPen(focus_color, 1.6))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(
                rect.adjusted(2.4, 2.4, -2.4, -2.4), max(2.0, radius - 2.4), max(2.0, radius - 2.4)
            )
        painter.restore()
        painter.end()

    def _paint_spinner(self, painter: QPainter, center: QPointF) -> None:
        radius = 8.5
        circle = QRectF(center.x() - radius, center.y() - radius, radius * 2, radius * 2)
        track = QColor(theme.ON_ACCENT)
        track.setAlphaF(0.28)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(track, 2.6))
        painter.drawEllipse(circle)
        arc = QPen(QColor(theme.ON_ACCENT), 2.6)
        arc.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(arc)
        angle = self._spin_angle if animations_enabled() else 35.0
        start = int((90.0 - angle) * 16.0)
        painter.drawArc(circle, start, int(-110.0 * 16.0))

    def _paint_check(self, painter: QPainter, center: QPointF) -> None:
        progress = self._check_progress if animations_enabled() else 1.0
        progress = max(0.0, min(1.0, progress))
        a = QPointF(center.x() - 7.5, center.y() + 0.2)
        b = QPointF(center.x() - 2.4, center.y() + 5.4)
        c = QPointF(center.x() + 8.2, center.y() - 5.8)
        first = math.hypot(b.x() - a.x(), b.y() - a.y())
        second = math.hypot(c.x() - b.x(), c.y() - b.y())
        total = first + second
        drawn = total * progress
        pen = QPen(QColor(theme.ON_ACCENT), 2.8)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        if drawn <= 0.0:
            return
        if drawn <= first:
            fraction = drawn / first
            end = QPointF(a.x() + (b.x() - a.x()) * fraction, a.y() + (b.y() - a.y()) * fraction)
            painter.drawLine(a, end)
            return
        painter.drawLine(a, b)
        fraction = (drawn - first) / second
        end = QPointF(b.x() + (c.x() - b.x()) * fraction, b.y() + (c.y() - b.y()) * fraction)
        painter.drawLine(b, end)


class SlidingGrid(QFrame):
    """Grid of checkable buttons with one accent pill sliding behind them.

    The buttons themselves are drawn transparent by QSS (``picker``), so the
    highlight can glide from the previous selection to the new one with a
    spring-like ease instead of jumping between two checked rectangles.
    """

    def __init__(
        self,
        group: QButtonGroup,
        *,
        columns: int = 5,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._group = group
        self._pill_rect = QRectF()
        self._pill_anim: QVariantAnimation | None = None
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self._grid = QGridLayout(self)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setHorizontalSpacing(8)
        self._grid.setVerticalSpacing(8)
        for column in range(columns):
            self._grid.setColumnStretch(column, 1)
        group.buttonToggled.connect(self._on_toggled)

    def add_button(self, button: QAbstractButton, row: int, column: int) -> None:
        button.setProperty("picker", True)
        self._grid.addWidget(button, row, column)

    def pill_rect(self) -> QRectF:
        return QRectF(self._pill_rect)

    def _target_rect(self) -> QRectF:
        button = self._group.checkedButton()
        if button is None or button.width() <= 0 or not button.isVisible():
            return QRectF()
        top_left = button.mapTo(self, button.rect().topLeft())
        return QRectF(
            float(top_left.x()),
            float(top_left.y()),
            float(button.width()),
            float(button.height()),
        )

    def _on_toggled(self, _button: object, checked: bool) -> None:
        if checked:
            self.sync(animate=True)

    def sync(self, *, animate: bool) -> None:
        """Move the pill to the checked button (or hide it when none is)."""
        target = self._target_rect()
        if self._pill_anim is not None:
            self._pill_anim.stop()
            self._pill_anim = None
        if not animate or not animations_enabled() or self._pill_rect.isNull() or target.isNull():
            self._pill_rect = QRectF(target)
            self.update()
            return
        animation = QVariantAnimation(self)
        animation.setStartValue(QRectF(self._pill_rect))
        animation.setEndValue(QRectF(target))
        animation.setDuration(260)
        easing = QEasingCurve(QEasingCurve.Type.OutBack)
        easing.setOvershoot(1.08)
        animation.setEasingCurve(easing)
        animation.valueChanged.connect(self._on_pill_step)
        animation.start()
        self._pill_anim = animation

    def _on_pill_step(self, value: object) -> None:
        if isinstance(value, QRectF):
            self._pill_rect = value
            self.update()

    def resizeEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        super().resizeEvent(event)
        self.sync(animate=False)

    def showEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        super().showEvent(event)
        self.sync(animate=False)

    def paintEvent(self, event: QPaintEvent) -> None:
        super().paintEvent(event)
        if self._pill_rect.isNull() or self._pill_rect.width() <= 1.0:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        pill = self._pill_rect.adjusted(0.5, 0.5, -0.5, -0.5)
        gradient = QLinearGradient(pill.topLeft(), pill.bottomLeft())
        top = QColor(theme.ACCENT)
        top.setAlphaF(0.26)
        bottom = QColor(theme.ACCENT)
        bottom.setAlphaF(0.12)
        gradient.setColorAt(0.0, top)
        gradient.setColorAt(1.0, bottom)
        border = QColor(theme.ACCENT)
        border.setAlphaF(0.50)
        painter.setPen(QPen(border, 1.0))
        painter.setBrush(QBrush(gradient))
        painter.drawRoundedRect(pill, 11.0, 11.0)
        painter.end()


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
            track = QColor("#333442")
        elif on < 0.5:
            track = QColor("#2A2B38")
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
        painter.setBrush(QColor(theme.TEXT if self.isEnabled() else "#77757F"))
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
        self.text = make_label("Подключение…", "muted")
        self.text.setStyleSheet("font-size: 12px; font-weight: 700;")
        layout.addWidget(self.dot)
        layout.addWidget(self.text, 1)
        self._apply_dot(theme.YELLOW)

    def _apply_dot(self, color: str) -> None:
        self.dot.setStyleSheet(f"background: {color}; border-radius: 5px;")

    def set_rail(self, rail: bool) -> None:
        """Hide the caption and centre the dot when the sidebar folds to a rail."""
        if getattr(self, "_rail", False) == rail:
            return
        self._rail = rail
        self.text.setVisible(not rail)
        layout = self.layout()
        if layout is not None:
            side = 13 if rail else 11
            layout.setContentsMargins(side, 9, 12 if not rail else 13, 9)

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

        ink = QColor(theme.BG)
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
        self.close_button = make_button("Скрыть", variant="ghost")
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
        self.caption = make_label("Ожидание мыши", "dim")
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
        self.setText(f"Профиль {self.profile + 1}")
        self.setIcon(color_dot_icon(self._color))
        self.setProperty("onboard", "true" if self._active else "false")
        hex_color = "#{:02X}{:02X}{:02X}".format(*self._color)
        suffix = " · активен на мыши" if self._active else ""
        self.setToolTip(f"Профиль {self.profile + 1}: {self._effect} ({hex_color}){suffix}")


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
            self.value_label.setText("Не используется")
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
