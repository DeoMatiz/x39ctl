"""Custom painted visuals: colour dots, the DPI bar chart and the glow preview."""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QHideEvent,
    QIcon,
    QLinearGradient,
    QPainter,
    QPaintEvent,
    QPen,
    QPixmap,
    QRadialGradient,
    QShowEvent,
)
from PySide6.QtWidgets import QSizePolicy, QWidget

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


class DpiBars(QWidget):
    """Horizontal bar chart of the five DPI stages of one profile."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._stages: tuple[DpiStage, ...] = ()
        self._active: int | None = None
        self.setFixedHeight(164)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_data(self, stages: tuple[DpiStage, ...] | None, active_stage: int | None) -> None:
        self._stages = tuple(stages) if stages else ()
        self._active = active_stage
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = self.rect()
        if not self._stages:
            painter.setPen(QColor(theme.DIM))
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, "No DPI data - connect the mouse")
            painter.end()
            return

        row_height = 30
        top = 5
        left_width = 34
        right_width = 92
        bar_left = left_width + 6
        bar_width = max(24, rect.width() - bar_left - right_width - 8)
        max_dpi = max([32000, *(stage.x_dpi for stage in self._stages)])

        font = QFont(self.font())
        font.setPointSizeF(max(8.5, font.pointSizeF() - 1.5))
        painter.setFont(font)

        for index, stage in enumerate(self._stages):
            y = top + index * row_height
            active = self._active == stage.stage
            painter.setPen(QColor(theme.TEXT if active else theme.DIM))
            painter.drawText(
                QRectF(0, y, left_width, row_height - 6),
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                f"S{stage.stage}",
            )

            bar_y = y + (row_height - 6 - 10) / 2.0
            track = QRectF(bar_left, bar_y, bar_width, 10)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#16233C"))
            painter.drawRoundedRect(track, 5, 5)

            ratio = 0.10 + 0.90 * (stage.x_dpi / max_dpi)
            fill_width = max(10.0, bar_width * ratio)
            fill = QRectF(bar_left, bar_y, fill_width, 10)
            if active:
                gradient = QLinearGradient(fill.topLeft(), fill.topRight())
                gradient.setColorAt(0.0, QColor(theme.ACCENT))
                gradient.setColorAt(1.0, QColor(theme.CYAN))
                painter.setBrush(QBrush(gradient))
            else:
                painter.setBrush(QColor("#31497A"))
            painter.drawRoundedRect(fill, 5, 5)

            value = f"{stage.x_dpi:,} DPI"
            painter.setPen(QColor(theme.TEXT if active else theme.MUTED))
            painter.drawText(
                QRectF(bar_left + bar_width + 8, y, right_width - 8, row_height - 6),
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
        if self.isVisible() and self._animation() is not None:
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
        glow.setColorAt(0.0, QColor(120, 135, 165, 36))
        glow.setColorAt(1.0, QColor(120, 135, 165, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(glow))
        painter.drawEllipse(center, radius * 0.8, radius * 0.8)
        sphere = QRadialGradient(center - QPointF(orb * 0.3, orb * 0.3), orb * 1.5)
        sphere.setColorAt(0.0, QColor("#2A3650"))
        sphere.setColorAt(1.0, QColor("#131C2E"))
        painter.setBrush(QBrush(sphere))
        painter.drawEllipse(center, orb, orb)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor("#33415F"), 1.2))
        painter.drawEllipse(center, orb, orb)
