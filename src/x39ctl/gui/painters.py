"""Custom painted visuals: the mouse render, DPI bars and the glow preview."""

from __future__ import annotations

import math
import os

from PySide6.QtCore import (
    QEasingCurve,
    QEvent,
    QPointF,
    QRectF,
    QSize,
    Qt,
    QTimer,
    QVariantAnimation,
    Signal,
)
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QHideEvent,
    QIcon,
    QLinearGradient,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPaintEvent,
    QPen,
    QPixmap,
    QRadialGradient,
    QShowEvent,
)
from PySide6.QtWidgets import QApplication, QSizePolicy, QWidget

from ..colors import RGB
from ..protocol import DpiStage
from . import theme

#: How each effect key animates in the preview orb.
_ANIMATED: dict[int | str, str] = {
    0: "breathing",
    1: "rainbow",
    3: "pulse",
    4: "pulse",
    5: "dual",
    6: "flash",
    8: "double",
}

#: Labels printed on the twelve side-keypad buttons, in reading order.
_SIDE_LABELS: tuple[str, ...] = ("1", "2", "3", "4", "5", "6", "7", "8", "9", "0", "+", "-")


def animations_enabled() -> bool:
    """Honour an explicit reduced-motion request from the environment or app."""
    flag = os.environ.get("X39CTL_REDUCED_MOTION", "").strip().lower()
    if flag in {"1", "true", "yes", "on"}:
        return False
    app = QApplication.instance()
    return not (app is not None and bool(app.property("reducedMotion")))


def color_dot_icon(rgb: RGB, size: int = 12) -> QIcon:
    """A small anti-aliased colour dot for buttons and lists."""
    ratio = 2
    pixmap = QPixmap(size * ratio, size * ratio)
    pixmap.setDevicePixelRatio(ratio)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(QPen(QColor(255, 255, 255, 90), 1))
    painter.setBrush(QColor(*rgb))
    painter.drawEllipse(QRectF(1, 1, size - 2, size - 2))
    painter.end()
    return QIcon(pixmap)


def glyph_icon(name: str, color: str = theme.MUTED, size: int = 18) -> QIcon:
    """A small line icon for the sidebar and inline hints."""
    ratio = 2
    pixmap = QPixmap(size * ratio, size * ratio)
    pixmap.setDevicePixelRatio(ratio)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    pen = QPen(QColor(color), 1.5)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)

    if name == "overview":
        for x, y in ((2, 2), (10, 2), (2, 10), (10, 10)):
            painter.drawRoundedRect(QRectF(x, y, 6, 6), 2, 2)
    elif name == "dpi":
        painter.drawEllipse(QPointF(9, 9), 5.2, 5.2)
        painter.drawEllipse(QPointF(9, 9), 1.3, 1.3)
        painter.drawLine(QPointF(9, 1), QPointF(9, 3.6))
        painter.drawLine(QPointF(9, 14.4), QPointF(9, 17))
        painter.drawLine(QPointF(1, 9), QPointF(3.6, 9))
        painter.drawLine(QPointF(14.4, 9), QPointF(17, 9))
    elif name == "lighting":
        painter.drawEllipse(QPointF(9, 9), 3.4, 3.4)
        for step in range(8):
            angle = math.radians(step * 45.0)
            start = QPointF(9 + math.cos(angle) * 5.8, 9 + math.sin(angle) * 5.8)
            end = QPointF(9 + math.cos(angle) * 7.6, 9 + math.sin(angle) * 7.6)
            painter.drawLine(start, end)
    elif name == "macros":
        painter.drawRoundedRect(QRectF(2, 4.5, 14, 9), 2, 2)
        for key_x in (5.2, 9.0, 12.8):
            painter.drawLine(QPointF(key_x, 7.2), QPointF(key_x, 10.8))
        painter.drawLine(QPointF(5.2, 12.6), QPointF(12.8, 12.6))
    elif name == "presets":
        painter.drawRoundedRect(QRectF(5.2, 2.4, 10.4, 10.4), 2, 2)
        painter.drawRoundedRect(QRectF(2.4, 5.2, 10.4, 10.4), 2, 2)
    elif name == "settings":
        for row_y, knob_x in ((5.0, 6.0), (9.0, 12.0), (13.0, 7.5)):
            painter.drawLine(QPointF(2, row_y), QPointF(16, row_y))
            painter.setBrush(QColor(theme.BG))
            painter.drawEllipse(QPointF(knob_x, row_y), 2.0, 2.0)
            painter.setBrush(Qt.BrushStyle.NoBrush)
    elif name == "refresh":
        painter.drawArc(QRectF(3.2, 3.2, 11.6, 11.6), 60 * 16, 280 * 16)
        painter.drawLine(QPointF(12.3, 3.4), QPointF(14.4, 6.3))
        painter.drawLine(QPointF(14.4, 6.3), QPointF(11.0, 6.9))
    else:
        painter.drawEllipse(QPointF(9, 9), 5.5, 5.5)

    painter.end()
    return QIcon(pixmap)


class DpiBars(QWidget):
    """Horizontal bar chart of the five DPI stages of one profile."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._stages: tuple[DpiStage, ...] = ()
        self._active: int | None = None
        self._hover = -1
        self._reveal = 1.0
        self._anim: QVariantAnimation | None = None
        self.setFixedHeight(172)
        self.setMouseTracking(True)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_data(self, stages: tuple[DpiStage, ...] | None, active_stage: int | None) -> None:
        if self._anim is not None:
            self._anim.stop()
            self._anim = None
        self._stages = tuple(stages) if stages else ()
        self._active = active_stage
        self._hover = -1
        if self._stages and animations_enabled():
            self._reveal = 0.0
            anim = QVariantAnimation(self)
            anim.setStartValue(0.0)
            anim.setEndValue(1.0)
            anim.setDuration(460)
            anim.setEasingCurve(QEasingCurve.Type.OutCubic)
            anim.valueChanged.connect(self._on_reveal)
            anim.finished.connect(self._finish_reveal)
            self._anim = anim
            anim.start()
        else:
            self._reveal = 1.0
        self.update()

    def _on_reveal(self, value: float) -> None:
        self._reveal = max(0.0, min(1.0, float(value)))
        self.update()

    def _finish_reveal(self) -> None:
        self._reveal = 1.0
        self._anim = None

    # -- hover -------------------------------------------------------------
    def _top(self) -> float:
        return 6.0

    def _row_height(self) -> float:
        return max(27.0, (self.height() - self._top() * 2) / 5.0)

    def _row_at(self, y: float) -> int:
        if not self._stages:
            return -1
        index = int((y - self._top()) // self._row_height())
        return index if 0 <= index < len(self._stages) else -1

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        index = self._row_at(event.position().y())
        if index != self._hover:
            self._hover = index
            if 0 <= index < len(self._stages):
                stage = self._stages[index]
                link = "linked X/Y" if stage.link else f"X {stage.x_dpi:,} · Y {stage.y_dpi:,}"
                self.setToolTip(
                    f"Stage {stage.stage} · {stage.x_dpi:,} DPI\n{link}\nClick the radio button "
                    "on the DPI tab to make this stage active."
                )
            else:
                self.setToolTip("")
            self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event: QEvent) -> None:
        self._hover = -1
        self.setToolTip("")
        self.update()
        super().leaveEvent(event)

    # -- painting ----------------------------------------------------------
    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = self.rect()
        if not self._stages:
            painter.setPen(QColor(theme.DIM))
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, "No DPI data — connect the mouse")
            painter.end()
            return

        top = self._top()
        row_height = self._row_height()
        left_width = 34
        right_width = 96
        bar_left = left_width + 10
        bar_width = max(24, rect.width() - bar_left - right_width - 10)
        max_dpi = max([32000, *(stage.x_dpi for stage in self._stages)])

        font = QFont(self.font())
        font.setPointSizeF(max(8.5, font.pointSizeF() - 1.5))
        painter.setFont(font)
        badge_font = QFont(font)
        badge_font.setPointSizeF(max(7.5, font.pointSizeF() - 0.5))
        badge_font.setBold(True)

        for index, stage in enumerate(self._stages):
            y = top + index * row_height
            active = self._active == stage.stage
            hovered = self._hover == index

            if active or hovered:
                background = QColor(theme.ACCENT)
                background.setAlpha(24 if active else 9)
                painter.setPen(QPen(QColor(183, 164, 255, 56 if active else 18), 1))
                painter.setBrush(background)
                painter.drawRoundedRect(
                    QRectF(0, y + 1, rect.width(), row_height - 4), 9, 9
                )

            badge = QRectF(2, y + row_height / 2 - 10, 22, 20)
            painter.setPen(Qt.PenStyle.NoPen)
            if active:
                painter.setBrush(QColor(theme.ACCENT))
            else:
                painter.setBrush(QColor("#252632"))
            painter.drawRoundedRect(badge, 6, 6)
            painter.setFont(badge_font)
            painter.setPen(QColor(theme.BG if active else theme.MUTED))
            painter.drawText(badge, Qt.AlignmentFlag.AlignCenter, f"S{stage.stage}")

            bar_y = y + (row_height - 9) / 2.0
            track = QRectF(bar_left, bar_y, bar_width, 9)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#252632"))
            painter.drawRoundedRect(track, 4.5, 4.5)

            ratio = 0.10 + 0.90 * (stage.x_dpi / max_dpi)
            fill_width = max(9.0, bar_width * ratio * self._reveal)
            fill = QRectF(bar_left, bar_y, fill_width, 9)
            if active:
                gradient = QLinearGradient(fill.topLeft(), fill.topRight())
                gradient.setColorAt(0.0, QColor(theme.ACCENT))
                gradient.setColorAt(1.0, QColor(theme.CYAN))
                painter.setBrush(QBrush(gradient))
            else:
                painter.setBrush(QColor("#55546A"))
            painter.drawRoundedRect(fill, 4.5, 4.5)
            if active:
                painter.setBrush(QColor(theme.TEXT))
                painter.drawEllipse(QPointF(bar_left + fill_width - 2, bar_y + 4.5), 3.2, 3.2)

            value = f"{stage.x_dpi:,} DPI"
            painter.setFont(font)
            value_font = QFont(font)
            value_font.setBold(active)
            painter.setFont(value_font)
            painter.setPen(QColor(theme.TEXT if active else theme.MUTED))
            painter.drawText(
                QRectF(bar_left + bar_width + 10, y, right_width - 10, row_height - 2),
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
                value,
            )
        painter.end()


class ColorOrb(QWidget):
    """A glowing orb that previews the selected lighting effect."""

    def __init__(self, diameter: int = 120, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._diameter = diameter
        self.setFixedSize(diameter, diameter)
        self._color: RGB = (1, 255, 255)
        self._mode_key: int | str | None = None
        self._brightness = 9
        self._speed = 5
        self._enabled = False
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(40)
        self._timer.timeout.connect(self._tick)

    # -- state -------------------------------------------------------------
    def set_state(
        self,
        color: RGB,
        mode_key: int | str | None,
        brightness: int = 9,
        speed: int = 5,
        *,
        enabled: bool = True,
    ) -> None:
        self._color = (int(color[0]), int(color[1]), int(color[2]))
        self._mode_key = mode_key
        self._brightness = max(0, min(9, int(brightness)))
        self._speed = max(0, min(9, int(speed)))
        self._enabled = enabled and mode_key not in (None, 7)
        self._sync_timer()
        self.update()

    def _animation(self) -> str | None:
        if not self._enabled or not isinstance(self._mode_key, int):
            return None
        return _ANIMATED.get(self._mode_key)

    def _sync_timer(self) -> None:
        if animations_enabled() and self.isVisible() and self._animation() is not None:
            if not self._timer.isActive():
                self._timer.start()
        else:
            self._timer.stop()

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self._sync_timer()

    def hideEvent(self, event: QHideEvent) -> None:
        super().hideEvent(event)
        self._timer.stop()

    def _tick(self) -> None:
        style = self._animation()
        if style is None:
            self._timer.stop()
            return
        rate = 0.014 + 0.006 * self._speed
        if style == "rainbow":
            rate *= 0.9
        elif style == "flash":
            rate *= 0.55
        elif style == "double":
            rate *= 1.3
        self._phase = (self._phase + rate) % 1.0
        self.update()

    def _effective(self) -> tuple[QColor, float]:
        style = self._animation() or "static"
        t = self._phase
        color = QColor(*self._color)
        factor = 1.0
        if style == "breathing":
            factor = 0.62 + 0.38 * (0.5 + 0.5 * math.sin(2.0 * math.pi * t))
        elif style == "rainbow":
            color = QColor.fromHsvF((t + 0.02) % 1.0, 0.82, 1.0)
        elif style == "flash":
            factor = 1.0 if t < 0.22 else 0.12
        elif style == "double":
            factor = 0.45 + 0.55 * (0.5 + 0.5 * math.sin(4.0 * math.pi * t))
        elif style == "dual":
            wave = 0.5 + 0.5 * math.sin(2.0 * math.pi * t)
            hue = color.hsvHueF() if color.hsvHueF() >= 0 else 0.0
            if wave < 0.25:
                color = QColor.fromHsvF((hue + 0.5) % 1.0, 0.75, 1.0)
            factor = 0.55 + 0.45 * abs(math.sin(2.0 * math.pi * t))
        elif style == "pulse":
            factor = 0.55 + 0.45 * (0.5 + 0.5 * math.sin(2.0 * math.pi * t))
        factor *= 0.25 + 0.75 * (self._brightness / 9.0)
        return color, max(0.0, min(1.0, factor))

    # -- painting ----------------------------------------------------------
    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect())
        center = rect.center()
        radius = min(rect.width(), rect.height()) * 0.5
        orb = radius * 0.46

        if not self._enabled:
            self._paint_off(painter, center, radius, orb)
            painter.end()
            return

        color, factor = self._effective()
        glow = QRadialGradient(center, radius)
        glow_inner = QColor(color)
        glow_inner.setAlphaF(0.40 * factor)
        glow_outer = QColor(color)
        glow_outer.setAlphaF(0.0)
        glow.setColorAt(0.0, glow_inner)
        glow.setColorAt(1.0, glow_outer)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(glow))
        painter.drawEllipse(center, radius, radius)

        dim = QColor.fromRgbF(color.redF() * factor, color.greenF() * factor, color.blueF() * factor)
        light = dim.lighter(140)
        dark = QColor.fromRgbF(dim.redF() * 0.42, dim.greenF() * 0.42, dim.blueF() * 0.42)
        sphere = QRadialGradient(center - QPointF(orb * 0.32, orb * 0.34), orb * 1.55)
        sphere.setColorAt(0.0, light)
        sphere.setColorAt(0.45, dim)
        sphere.setColorAt(1.0, dark)
        painter.setBrush(QBrush(sphere))
        painter.drawEllipse(center, orb, orb)

        highlight_center = center - QPointF(orb * 0.36, orb * 0.4)
        highlight = QRadialGradient(highlight_center, orb * 0.5)
        highlight.setColorAt(0.0, QColor(255, 255, 255, int(115 * min(1.0, factor + 0.2))))
        highlight.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setBrush(QBrush(highlight))
        painter.drawEllipse(highlight_center, orb * 0.5, orb * 0.5)

        painter.setBrush(Qt.BrushStyle.NoBrush)
        ring = QColor(color)
        ring.setAlphaF(0.35 * factor + 0.1)
        painter.setPen(QPen(ring, 1.2))
        painter.drawEllipse(center, orb + 3, orb + 3)
        painter.end()

    def _paint_off(self, painter: QPainter, center: QPointF, radius: float, orb: float) -> None:
        glow = QRadialGradient(center, radius * 0.8)
        glow.setColorAt(0.0, QColor(175, 170, 160, 36))
        glow.setColorAt(1.0, QColor(175, 170, 160, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(glow))
        painter.drawEllipse(center, radius * 0.8, radius * 0.8)
        sphere = QRadialGradient(center - QPointF(orb * 0.3, orb * 0.3), orb * 1.5)
        sphere.setColorAt(0.0, QColor("#30303C"))
        sphere.setColorAt(1.0, QColor("#16171F"))
        painter.setBrush(QBrush(sphere))
        painter.drawEllipse(center, orb, orb)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor("#3A3A48"), 1.2))
        painter.drawEllipse(center, orb, orb)


def effective_light(
    color: RGB,
    mode_key: int | str | None,
    brightness: int,
    phase: float,
) -> tuple[QColor, float]:
    """Resolve the colour and brightness of an effect at a point in time."""
    style = _ANIMATED.get(mode_key) if isinstance(mode_key, int) else None
    t = phase
    value = QColor(*color)
    factor = 1.0
    if style == "breathing":
        factor = 0.62 + 0.38 * (0.5 + 0.5 * math.sin(2.0 * math.pi * t))
    elif style == "rainbow":
        value = QColor.fromHsvF((t + 0.02) % 1.0, 0.82, 1.0)
    elif style == "flash":
        factor = 1.0 if t < 0.22 else 0.12
    elif style == "double":
        factor = 0.45 + 0.55 * (0.5 + 0.5 * math.sin(4.0 * math.pi * t))
    elif style == "dual":
        wave = 0.5 + 0.5 * math.sin(2.0 * math.pi * t)
        hue = value.hsvHueF() if value.hsvHueF() >= 0 else 0.0
        if wave < 0.25:
            value = QColor.fromHsvF((hue + 0.5) % 1.0, 0.75, 1.0)
        factor = 0.55 + 0.45 * abs(math.sin(2.0 * math.pi * t))
    elif style == "pulse":
        factor = 0.55 + 0.45 * (0.5 + 0.5 * math.sin(2.0 * math.pi * t))
    factor *= 0.25 + 0.75 * (max(0, min(9, int(brightness))) / 9.0)
    return value, max(0.0, min(1.0, factor))


#: Friendly names shown when hovering a button on the mouse render.
BUTTON_NAMES: dict[str, str] = {
    "main:1": "Left click",
    "main:2": "Right click",
    "main:3": "Wheel click",
    "main:4": "Fire key",
    "main:5": "DPI +",
    "main:6": "DPI -",
    **{f"side:{n}": f"Side key {label}" for n, label in enumerate(_SIDE_LABELS, start=1)},
    "extra:1": "Scroll Up (wheel)",
    "extra:2": "Scroll Down (wheel)",
}


class MouseView(QWidget):
    """Top-down render of the X-39 PRO with live lighting and button highlight.

    The drawing uses a fixed 230x320 canvas that is scaled to the widget, so it
    stays crisp at any size.  ``set_lighting`` mirrors the firmware effect and
    ``set_active_button`` highlights one of the twenty physical buttons.
    """

    buttonActivated = Signal(str)

    CANVAS_W = 230.0
    CANVAS_H = 320.0

    def __init__(self, parent: QWidget | None = None, *, interactive: bool = True) -> None:
        super().__init__(parent)
        self._interactive = interactive
        self._color: RGB = (91, 140, 255)
        self._mode_key: int | str | None = 2
        self._brightness = 9
        self._speed = 5
        self._enabled = True
        self._profile = 1
        self._active: str | None = None
        self._hover: str | None = None
        self._phase = 0.0
        self._scale = 1.0
        self._origin = QPointF(0.0, 0.0)
        self._timer = QTimer(self)
        self._timer.setInterval(50)
        self._timer.timeout.connect(self._tick)
        self.setMouseTracking(True)
        self.setMinimumSize(200, 266)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def sizeHint(self) -> QSize:
        return QSize(250, 340)

    # -- state -------------------------------------------------------------
    def set_lighting(
        self,
        color: RGB,
        mode_key: int | str | None,
        brightness: int = 9,
        speed: int = 5,
        *,
        enabled: bool = True,
    ) -> None:
        self._color = (int(color[0]), int(color[1]), int(color[2]))
        self._mode_key = mode_key
        self._brightness = max(0, min(9, int(brightness)))
        self._speed = max(0, min(9, int(speed)))
        self._enabled = enabled and mode_key not in (None, 7)
        self._sync_timer()
        self.update()

    def set_active_button(self, token: str | None) -> None:
        self._active = token
        self.update()

    def set_profile(self, profile: int) -> None:
        self._profile = max(1, int(profile))
        self.update()

    def _animation(self) -> str | None:
        if not self._enabled or not isinstance(self._mode_key, int):
            return None
        return _ANIMATED.get(self._mode_key)

    def _sync_timer(self) -> None:
        if animations_enabled() and self.isVisible() and self._animation() is not None:
            if not self._timer.isActive():
                self._timer.start()
        else:
            self._timer.stop()

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self._sync_timer()

    def hideEvent(self, event: QHideEvent) -> None:
        super().hideEvent(event)
        self._timer.stop()

    def _tick(self) -> None:
        style = self._animation()
        if style is None:
            self._timer.stop()
            return
        rate = 0.014 + 0.006 * self._speed
        if style == "rainbow":
            rate *= 0.9
        elif style == "flash":
            rate *= 0.55
        elif style == "double":
            rate *= 1.3
        self._phase = (self._phase + rate) % 1.0
        self.update()

    # -- geometry ----------------------------------------------------------
    def _regions(self) -> dict[str, QRectF]:
        regions: dict[str, QRectF] = {
            "main:1": QRectF(99, 12, 48, 118),
            "main:2": QRectF(153, 12, 48, 118),
            "main:3": QRectF(141, 26, 18, 78),
            "main:4": QRectF(137, 8, 26, 16),
            "main:5": QRectF(137, 106, 26, 16),
            "main:6": QRectF(126, 136, 48, 20),
            "extra:1": QRectF(112, 166, 34, 18),
            "extra:2": QRectF(154, 166, 34, 18),
        }
        for index in range(12):
            column, row = index % 3, index // 3
            regions[f"side:{index + 1}"] = QRectF(
                26 + column * 21, 114 + row * 41, 18, 36
            )
        return regions

    def _transform(self) -> tuple[float, float, float]:
        scale = min(self.width() / self.CANVAS_W, self.height() / self.CANVAS_H)
        self._scale = scale
        self._origin = QPointF(
            (self.width() - self.CANVAS_W * scale) / 2.0,
            (self.height() - self.CANVAS_H * scale) / 2.0,
        )
        return scale, self._origin.x(), self._origin.y()

    def _at(self, position: QPointF) -> str | None:
        scale, dx, dy = self._transform()
        if scale <= 0:
            return None
        canvas = QPointF((position.x() - dx) / scale, (position.y() - dy) / scale)
        for token, rect in self._regions().items():
            if rect.contains(canvas):
                return token
        return None

    # -- interaction -------------------------------------------------------
    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        token = self._at(event.position())
        if token != self._hover:
            self._hover = token
            self.setToolTip(BUTTON_NAMES.get(token, "") if token else "")
            self.setCursor(
                Qt.CursorShape.PointingHandCursor
                if token and self._interactive
                else Qt.CursorShape.ArrowCursor
            )
            self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event: QEvent) -> None:
        self._hover = None
        self.setToolTip("")
        self.update()
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._interactive:
            token = self._at(event.position())
            if token is not None:
                self.set_active_button(token)
                self.buttonActivated.emit(token)
        super().mouseReleaseEvent(event)

    # -- painting ----------------------------------------------------------
    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        scale, dx, dy = self._transform()
        painter.translate(dx, dy)
        painter.scale(scale, scale)

        light, factor = self._light()
        self._paint_glow(painter, light, factor)
        body = self._body_path()
        self._paint_body(painter, body, light, factor)
        regions = self._regions()
        self._paint_main_buttons(painter, body, regions)
        self._paint_wheel(painter, regions, light, factor)
        self._paint_extras(painter, regions, light, factor)
        self._paint_logo(painter, light, factor)
        self._paint_pad(painter, regions, light, factor)
        self._paint_footer(painter, light, factor)
        painter.end()

    def _light(self) -> tuple[QColor, float]:
        if not self._enabled:
            return QColor(theme.MUTED), 0.0
        return effective_light(self._color, self._mode_key, self._brightness, self._phase)

    def _body_path(self) -> QPainterPath:
        path = QPainterPath()
        path.moveTo(150, 8)
        path.cubicTo(178, 8, 196, 18, 202, 42)
        path.cubicTo(208, 64, 210, 96, 208, 132)
        path.cubicTo(206, 176, 200, 216, 188, 246)
        path.cubicTo(180, 266, 166, 276, 150, 276)
        path.cubicTo(134, 276, 120, 266, 112, 246)
        path.cubicTo(100, 216, 94, 176, 92, 132)
        path.cubicTo(90, 96, 92, 64, 98, 42)
        path.cubicTo(104, 18, 122, 8, 150, 8)
        path.closeSubpath()
        return path

    def _paint_glow(self, painter: QPainter, light: QColor, factor: float) -> None:
        if factor <= 0.01:
            return
        gradient = QRadialGradient(QPointF(150, 190), 130)
        inner = QColor(light)
        inner.setAlphaF(0.18 * factor)
        mid = QColor(light)
        mid.setAlphaF(0.07 * factor)
        outer = QColor(light)
        outer.setAlphaF(0.0)
        gradient.setColorAt(0.0, inner)
        gradient.setColorAt(0.55, mid)
        gradient.setColorAt(1.0, outer)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(gradient))
        painter.drawEllipse(QPointF(150, 184), 134, 150)

    def _paint_body(
        self, painter: QPainter, body: QPainterPath, light: QColor, factor: float
    ) -> None:
        gradient = QLinearGradient(QPointF(96, 10), QPointF(204, 272))
        gradient.setColorAt(0.0, QColor("#262733"))
        gradient.setColorAt(0.5, QColor("#1B1C26"))
        gradient.setColorAt(1.0, QColor("#12131A"))
        painter.setPen(QPen(QColor("#343544"), 1.3))
        painter.setBrush(QBrush(gradient))
        painter.drawPath(body)

        # A soft edge tint keeps the silhouette readable without turning the
        # whole outline into a neon tube.
        if factor > 0.01:
            rim = QColor(light)
            rim.setAlphaF(0.10 + 0.26 * factor)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(rim, 1.6))
            painter.drawPath(body)

    def _paint_main_buttons(
        self,
        painter: QPainter,
        body: QPainterPath,
        regions: dict[str, QRectF],
    ) -> None:
        painter.save()
        painter.setClipPath(body)
        for token in ("main:1", "main:2"):
            rect = regions[token]
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#22232F"))
            painter.drawRoundedRect(rect, 22, 22)
        painter.restore()

        seam = QColor("#0B0C12")
        seam.setAlphaF(0.9)
        painter.setPen(QPen(seam, 1.4))
        painter.drawLine(QPointF(150, 12), QPointF(150, 130))
        painter.setPen(QPen(QColor("#30313F"), 1.0))
        painter.drawLine(QPointF(100, 130), QPointF(200, 130))

        for token in ("main:1", "main:2"):
            self._paint_hover(painter, token, regions[token])
            self._paint_active(painter, token, regions[token])

    def _paint_wheel(
        self,
        painter: QPainter,
        regions: dict[str, QRectF],
        light: QColor,
        factor: float,
    ) -> None:
        wheel = regions["main:3"]
        painter.setPen(QPen(QColor("#343544"), 1.0))
        painter.setBrush(QColor("#0C0D13"))
        painter.drawRoundedRect(wheel.adjusted(-1.5, -1.5, 1.5, 1.5), 9, 9)

        tint = QColor(light if factor > 0.01 else QColor(theme.MUTED))
        tint.setAlphaF(0.16 + 0.62 * factor if factor > 0.01 else 0.22)
        painter.setPen(QPen(tint, 1.4))
        painter.setBrush(QColor("#181922"))
        painter.drawRoundedRect(wheel, 7, 7)

        ridge = QColor(theme.DIM)
        ridge.setAlphaF(0.55)
        painter.setPen(QPen(ridge, 1.0))
        for step in range(5):
            y = wheel.top() + 12 + step * 12
            painter.drawLine(QPointF(wheel.left() + 4, y), QPointF(wheel.right() - 4, y))

        if factor > 0.01:
            core = QColor(light)
            core.setAlphaF(0.30 * factor)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(core)
            painter.drawRoundedRect(wheel.adjusted(5, 8, -5, -8), 3, 3)

        self._paint_hover(painter, "main:3", wheel)
        self._paint_active(painter, "main:3", wheel)

        for token, direction in (("main:4", -1.0), ("main:5", 1.0)):
            rect = regions[token]
            self._paint_chevron(painter, rect, direction)
            self._paint_hover(painter, token, rect)

    def _paint_chevron(self, painter: QPainter, rect: QRectF, direction: float) -> None:
        center_x = rect.center().x()
        middle_y = rect.center().y()
        span = 4.0
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor("#6A6880"), 1.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        path = QPainterPath()
        path.moveTo(center_x - span, middle_y - direction * 2.0)
        path.lineTo(center_x, middle_y + direction * 2.0)
        path.lineTo(center_x + span, middle_y - direction * 2.0)
        painter.drawPath(path)

    def _paint_pad(
        self,
        painter: QPainter,
        regions: dict[str, QRectF],
        light: QColor,
        factor: float,
    ) -> None:
        painter.setPen(QPen(QColor(theme.BORDER_SOFT), 1.0))
        painter.setBrush(QColor("#0B0C12"))
        painter.drawRoundedRect(QRectF(22, 96, 72, 184), 12, 12)

        font = QFont(self.font())
        font.setPointSizeF(6.4)
        font.setBold(True)
        font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0.6)
        painter.setFont(font)
        painter.setPen(QColor(theme.DIM))
        painter.drawText(
            QRectF(24, 100, 68, 12), Qt.AlignmentFlag.AlignCenter, "SIDE KEYS"
        )

        for index in range(12):
            token = f"side:{index + 1}"
            rect = regions[token]
            self._paint_side_key(painter, token, rect, _SIDE_LABELS[index], light, factor)

    def _paint_side_key(
        self,
        painter: QPainter,
        token: str,
        rect: QRectF,
        label: str,
        light: QColor,
        factor: float,
    ) -> None:
        active = self._active == token
        hovered = self._hover == token
        if active:
            painter.setPen(QPen(QColor(theme.ACCENT_HOVER), 1.4))
            painter.setBrush(QColor(theme.ACCENT))
        elif hovered:
            painter.setPen(QPen(QColor(theme.ACCENT), 1.2))
            painter.setBrush(QColor("#2A2840"))
        else:
            painter.setPen(QPen(QColor("#30313F"), 1.0))
            painter.setBrush(QColor("#171822"))
        painter.drawRoundedRect(rect, 5, 5)

        if factor > 0.01 and not active:
            glow = QColor(light)
            glow.setAlphaF(0.20 + 0.55 * factor)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(glow)
            painter.drawRoundedRect(
                QRectF(rect.left() + 3, rect.bottom() - 6, rect.width() - 6, 2.2), 1.1, 1.1
            )

        font = QFont(self.font())
        font.setPointSizeF(8.0)
        font.setBold(active)
        painter.setFont(font)
        painter.setPen(QColor(theme.BG if active else theme.TEXT))
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, label)

    def _paint_extras(
        self,
        painter: QPainter,
        regions: dict[str, QRectF],
        light: QColor,
        factor: float,
    ) -> None:
        font = QFont(self.font())
        font.setPointSizeF(6.6)
        font.setBold(True)
        for token, label in (("main:6", "FIRE"), ("extra:1", "E1"), ("extra:2", "E2")):
            rect = regions[token]
            active = self._active == token
            hovered = self._hover == token
            if active:
                painter.setPen(QPen(QColor(theme.ACCENT_HOVER), 1.2))
                painter.setBrush(QColor(theme.ACCENT))
            else:
                painter.setPen(
                    QPen(QColor(theme.ACCENT) if hovered else QColor("#30313F"), 1.0)
                )
                painter.setBrush(QColor("#1D1C2A" if hovered else "#171822"))
            painter.drawRoundedRect(rect, 7, 7)

            if factor > 0.01 and not active:
                glow = QColor(light)
                glow.setAlphaF(0.14 + 0.35 * factor)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(glow)
                painter.drawRoundedRect(
                    QRectF(rect.left() + 6, rect.bottom() - 4, rect.width() - 12, 1.8),
                    0.9,
                    0.9,
                )

            painter.setFont(font)
            painter.setPen(QColor(theme.BG if active else theme.MUTED))
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, label)

    def _paint_logo(self, painter: QPainter, light: QColor, factor: float) -> None:
        center = QPointF(150, 212)
        if factor > 0.01:
            halo = QRadialGradient(center, 28)
            inner = QColor(light)
            inner.setAlphaF(0.30 * factor)
            outer = QColor(light)
            outer.setAlphaF(0.0)
            halo.setColorAt(0.0, inner)
            halo.setColorAt(1.0, outer)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(halo))
            painter.drawEllipse(center, 28, 28)

        mark = QPainterPath()
        points = [
            QPointF(150, 198),
            QPointF(158, 212),
            QPointF(150, 226),
            QPointF(142, 212),
        ]
        mark.moveTo(points[0])
        for point in points[1:]:
            mark.lineTo(point)
        mark.closeSubpath()

        color = QColor(light if factor > 0.01 else QColor(theme.DIM))
        color.setAlphaF(0.35 + 0.6 * factor if factor > 0.01 else 0.5)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(color, 1.4))
        painter.drawPath(mark)

        inner = QColor(color)
        inner.setAlphaF(0.18 + 0.35 * factor if factor > 0.01 else 0.2)
        painter.setBrush(inner)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawPath(mark)

    def _paint_footer(self, painter: QPainter, light: QColor, factor: float) -> None:
        font = QFont(self.font())
        font.setPointSizeF(6.8)
        font.setBold(True)
        font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.1)
        painter.setFont(font)
        painter.setPen(QColor(theme.DIM))
        painter.drawText(
            QRectF(90, 288, 120, 12), Qt.AlignmentFlag.AlignCenter, "X-39 PRO"
        )

        chip = QRectF(112, 300, 76, 16)
        fill = QColor(theme.ACCENT)
        fill.setAlphaF(0.12)
        edge = QColor(theme.ACCENT)
        edge.setAlphaF(0.45)
        painter.setBrush(fill)
        painter.setPen(QPen(edge, 1.0))
        painter.drawRoundedRect(chip, 8, 8)
        font.setPointSizeF(6.6)
        font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0.8)
        painter.setFont(font)
        painter.setPen(QColor(theme.ACCENT))
        painter.drawText(chip, Qt.AlignmentFlag.AlignCenter, f"PROFILE {self._profile}")

    def _paint_hover(self, painter: QPainter, token: str, rect: QRectF) -> None:
        if self._hover != token:
            return
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(183, 164, 255, 150), 1.4))
        painter.drawRoundedRect(rect.adjusted(2, 2, -2, -2), 10, 10)

    def _paint_active(self, painter: QPainter, token: str, rect: QRectF) -> None:
        if self._active != token:
            return
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(theme.ACCENT), 2.0))
        painter.drawRoundedRect(rect.adjusted(2, 2, -2, -2), 12, 12)
