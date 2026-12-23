"""Sidebar with a sliding active pill and an animated rail mode.

The visual language follows the reference sidebar pattern: one rounded
highlight glides between entries with a springy ease, the active icon picks up
the accent colour, and the whole sidebar can fold into a narrow icon rail whose
toggle chevron rotates when it flips.
"""

from __future__ import annotations

import math

from PySide6.QtCore import (
    QEasingCurve,
    QEvent,
    QPointF,
    QRectF,
    QSize,
    Qt,
    QVariantAnimation,
    Signal,
)
from PySide6.QtGui import (
    QBrush,
    QEnterEvent,
    QColor,
    QFont,
    QLinearGradient,
    QPainter,
    QPaintEvent,
    QPen,
    QResizeEvent,
)
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from . import theme
from .painters import animations_enabled, glyph_icon
from .widgets import StatusPill, escape_mnemonic, make_label

#: Width of the expanded sidebar and of the folded icon rail.
EXPANDED_WIDTH = 236
RAIL_WIDTH = 72

#: Height of one navigation entry.
NAV_HEIGHT = 42

#: Relative progress (0 = rail, 1 = expanded) at which each element appears.
_LABEL_START = 0.18
_LABEL_SPAN = 0.50


def _mix(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def _out_back(overshoot: float = 1.15) -> QEasingCurve:
    easing = QEasingCurve(QEasingCurve.Type.OutBack)
    easing.setOvershoot(overshoot)
    return easing


class BrandMark(QWidget):
    """Small painted logo tile: a gradient square with a mouse outline."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(30, 30)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(0.5, 0.5, 29.0, 29.0)
        gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
        gradient.setColorAt(0.0, QColor(theme.ACCENT))
        gradient.setColorAt(0.55, QColor(theme.ACCENT_HOVER))
        gradient.setColorAt(1.0, QColor(theme.CYAN))
        painter.setPen(QPen(QColor(255, 255, 255, 46), 1.0))
        painter.setBrush(QBrush(gradient))
        painter.drawRoundedRect(rect, 9, 9)

        pen = QPen(QColor(theme.ON_ACCENT), 1.7)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(QRectF(10.5, 7.5, 10.0, 16.0), 5.0, 5.0)
        painter.drawLine(QPointF(15.5, 11.0), QPointF(15.5, 13.5))
        painter.end()


class RailToggle(QPushButton):
    """Round edge button that folds and unfolds the sidebar."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(26, 26)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setToolTip("Collapse sidebar")
        self.setAccessibleName("Collapse sidebar")
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self._angle = 0.0
        self._hovered = False
        self._pressed = False
        self._animation: QVariantAnimation | None = None

    @property
    def angle(self) -> float:
        return self._angle

    def set_angle(self, angle: float) -> None:
        self._angle = angle
        self.update()

    def set_collapsed(self, collapsed: bool, *, animated: bool = True) -> None:
        target = 180.0 if collapsed else 0.0
        if self._animation is not None:
            self._animation.stop()
            self._animation = None
        if not animated or not animations_enabled():
            self._angle = target
            self.update()
        else:
            animation = QVariantAnimation(self)
            animation.setStartValue(self._angle)
            animation.setEndValue(target)
            animation.setDuration(460)
            animation.setEasingCurve(_out_back(1.6))
            animation.valueChanged.connect(lambda value: self.set_angle(float(value)))
            animation.start()
            self._animation = animation
        text = "Expand sidebar" if collapsed else "Collapse sidebar"
        self.setToolTip(text)
        self.setAccessibleName(text)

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

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        center = QPointF(self.width() / 2.0, self.height() / 2.0)
        scale = 0.92 if self._pressed else (1.06 if self._hovered else 1.0)
        painter.translate(center)
        painter.scale(scale, scale)
        painter.translate(-center)

        border = QColor(theme.BORDER)
        if self.hasFocus():
            border = QColor(theme.ACCENT)
        elif self._hovered:
            border = QColor(255, 255, 255, 60)
        painter.setPen(QPen(border, 1.4 if self.hasFocus() else 1.0))
        painter.setBrush(QColor(theme.CARD_HOVER if self._hovered else theme.CARD))
        painter.drawEllipse(QRectF(0.5, 0.5, self.width() - 1.0, self.height() - 1.0))

        pen = QPen(QColor(theme.TEXT if self._hovered else theme.MUTED), 1.8)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.translate(center)
        painter.rotate(self._angle)
        painter.drawLine(QPointF(2.2, -4.0), QPointF(-1.8, 0.0))
        painter.drawLine(QPointF(-1.8, 0.0), QPointF(2.2, 4.0))
        painter.end()


class NavButton(QPushButton):
    """Custom-painted sidebar entry: icon, fading label and keyboard focus ring.

    The moving highlight lives in :class:`Sidebar` behind the buttons; this
    button only draws its hover tint and content, so the pill can glide from
    one entry to another without re-polishing stylesheets.
    """

    def __init__(
        self,
        title: str,
        icon_name: str,
        *,
        tooltip: str = "",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(escape_mnemonic(title), parent)
        self._title = title
        self._icon_name = icon_name
        self._hovered = False
        self._pressed = False
        self._label_alpha = 1.0
        self._icon_scale = 1.0
        self._icon_anim: QVariantAnimation | None = None
        self.setProperty("nav", True)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setAccessibleName(title)
        if tooltip:
            self.setToolTip(tooltip)
        self.setIconSize(QSize(18, 18))
        self.setFixedHeight(NAV_HEIGHT)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setIcon(glyph_icon(icon_name, theme.MUTED, 18))
        self.toggled.connect(self._on_toggled)

    @property
    def title(self) -> str:
        return self._title

    def set_label_alpha(self, alpha: float) -> None:
        alpha = max(0.0, min(1.0, alpha))
        if abs(alpha - self._label_alpha) > 1e-3:
            self._label_alpha = alpha
            self.update()

    def sizeHint(self) -> QSize:
        return QSize(EXPANDED_WIDTH - 32, NAV_HEIGHT)

    def minimumSizeHint(self) -> QSize:
        return QSize(40, NAV_HEIGHT)

    def _sync_icon(self) -> None:
        if self.isChecked():
            color = theme.ACCENT
        elif self._hovered:
            color = theme.TEXT
        else:
            color = theme.MUTED
        self.setIcon(glyph_icon(self._icon_name, color, 18))

    def _on_toggled(self, checked: bool) -> None:
        self._sync_icon()
        if self._icon_anim is not None:
            self._icon_anim.stop()
        if not animations_enabled():
            self._icon_scale = 1.0
            self.update()
            return
        animation = QVariantAnimation(self)
        animation.setStartValue(0.0)
        animation.setEndValue(1.0)
        animation.setDuration(420)
        animation.setEasingCurve(QEasingCurve(QEasingCurve.Type.OutCubic))
        animation.valueChanged.connect(lambda value: self._pop_icon(float(value), checked))
        animation.start()
        self._icon_anim = animation

    def _pop_icon(self, value: float, checked: bool) -> None:
        wave = math.sin(math.pi * max(0.0, min(1.0, value)))
        self._icon_scale = 1.0 + 0.14 * wave if checked else 1.0 - 0.04 * wave
        self.update()

    def enterEvent(self, event: QEnterEvent) -> None:
        self._hovered = True
        self._sync_icon()
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event: QEvent) -> None:
        self._hovered = False
        self._pressed = False
        self._sync_icon()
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

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        checked = self.isChecked()

        if self._hovered and not checked:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(255, 255, 255, 10))
            painter.drawRoundedRect(rect, 12, 12)
        if self._pressed:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(0, 0, 0, 28))
            painter.drawRoundedRect(rect, 12, 12)

        rail = self._label_alpha < 0.05
        icon_size = 18.0
        if rail:
            icon_rect = QRectF(
                (self.width() - icon_size) / 2.0,
                (self.height() - icon_size) / 2.0,
                icon_size,
                icon_size,
            )
        else:
            icon_x = _mix(self.width() / 2.0 - icon_size / 2.0, 13.0, self._label_alpha)
            icon_rect = QRectF(icon_x, (self.height() - icon_size) / 2.0, icon_size, icon_size)

        painter.save()
        center = icon_rect.center()
        painter.translate(center)
        painter.scale(self._icon_scale, self._icon_scale)
        painter.translate(-center)
        self.icon().paint(painter, icon_rect.toRect(), Qt.AlignmentFlag.AlignCenter)
        painter.restore()

        if self._label_alpha > 0.05:
            painter.setOpacity(self._label_alpha)
            font = QFont(self.font())
            font.setPixelSize(13)
            font.setWeight(QFont.Weight.Bold if checked else QFont.Weight.DemiBold)
            painter.setFont(font)
            color = theme.TEXT if (checked or self._hovered) else theme.MUTED
            painter.setPen(QColor(color))
            text_rect = QRectF(41.0, 0.0, max(0.0, self.width() - 46.0), self.height())
            metrics = painter.fontMetrics()
            text = metrics.elidedText(self._title, Qt.TextElideMode.ElideRight, int(text_rect.width()))
            painter.drawText(text_rect, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, text)

        if self.hasFocus():
            painter.setOpacity(1.0)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(theme.ACCENT), 1.6))
            painter.drawRoundedRect(rect.adjusted(0.8, 0.8, -0.8, -0.8), 11, 11)
        painter.end()


class Sidebar(QFrame):
    """Navigation sidebar with sliding highlight and animated rail collapse."""

    railChanged = Signal(bool)

    def __init__(
        self,
        items: tuple[tuple[str, str], ...],
        icons: tuple[str, ...],
        sections: dict[int, str],
        *,
        version: str,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("Sidebar")
        self.setFixedWidth(EXPANDED_WIDTH)
        self._rail = False
        self._width = float(EXPANDED_WIDTH)
        self._pill = QRectF()
        self._pill_anim: QVariantAnimation | None = None
        self._width_anim: QVariantAnimation | None = None
        self._section_labels: list[tuple[int, QLabel]] = []
        self._setting_up = True

        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(16, 20, 16, 16)
        self._layout.setSpacing(5)

        # -- header ---------------------------------------------------------
        self._header = QWidget(self)
        self._header_layout = QHBoxLayout(self._header)
        self._header_layout.setContentsMargins(2, 0, 2, 0)
        self._header_layout.setSpacing(10)
        self.brand_mark = BrandMark()
        self._header_layout.addWidget(self.brand_mark)

        self._brand_text = QWidget()
        brand_column = QVBoxLayout(self._brand_text)
        brand_column.setContentsMargins(0, 0, 0, 0)
        brand_column.setSpacing(0)
        self.brand_label = make_label("x39ctl", "brand")
        self.subtitle = make_label("X-39 PRO CONTROL", "brand-sub")
        self.subtitle.setStyleSheet("font-size: 8px; letter-spacing: 1px;")
        brand_column.addWidget(self.brand_label)
        brand_column.addWidget(self.subtitle)
        self._header_layout.addWidget(self._brand_text)
        self._header_layout.addStretch(1)
        self.version_chip = make_label(f"v{version}", "chip")
        self.version_chip.setStyleSheet(
            f"QLabel {{ background: {theme.INPUT_BG}; border: 1px solid {theme.BORDER_SOFT}; border-radius: 8px;"
            f" padding: 2px 6px; font-size: 10px; font-weight: 700; color: {theme.MUTED}; }}"
        )
        self._header_layout.addWidget(self.version_chip, 0, Qt.AlignmentFlag.AlignVCenter)
        self._layout.addWidget(self._header)
        self._layout.addSpacing(12)

        # -- navigation -----------------------------------------------------
        self._nav_group = QButtonGroup(self)
        self._nav_group.setExclusive(True)
        self._nav_buttons: list[NavButton] = []
        for index, (title, tooltip) in enumerate(items):
            caption = sections.get(index)
            if caption is not None:
                section = make_label(caption, "brand-sub")
                section.setContentsMargins(9, 8 if index else 0, 0, 4)
                self._layout.addWidget(section)
                self._section_labels.append((index, section))
            button = NavButton(title, icons[index], tooltip=f"{tooltip} (Ctrl+{index + 1})")
            self._nav_buttons.append(button)
            self._nav_group.addButton(button, index)
            self._layout.addWidget(button)
        self._nav_group.buttonToggled.connect(self._on_nav_toggled)

        self._layout.addStretch(1)

        # -- footer ---------------------------------------------------------
        self.status_pill = StatusPill()
        self._layout.addWidget(self.status_pill)
        self._layout.addSpacing(4)

        self.refresh_button = QPushButton(escape_mnemonic("Refresh"), self)
        self.refresh_button.setToolTip("Read the mouse again (Ctrl+R or F5)")
        self.refresh_button.setIcon(glyph_icon("refresh"))
        self.refresh_button.setIconSize(QSize(16, 16))
        self.refresh_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self._layout.addWidget(self.refresh_button)

        self.footer = make_label("Unofficial \u00b7 MIT licence", "dim")
        self.footer.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self._layout.addSpacing(4)
        self._layout.addWidget(self.footer)

        # -- rail toggle (manually positioned so it can hug the edge) ------
        self.toggle_button = RailToggle(self)
        self.toggle_button.clicked.connect(self.toggle_rail)

        self._apply_width(EXPANDED_WIDTH)
        self._place_toggle()
        self._setting_up = False

    # -- geometry ----------------------------------------------------------
    @property
    def is_rail(self) -> bool:
        return self._rail

    def sizeHint(self) -> QSize:
        return QSize(EXPANDED_WIDTH, 600)

    def _place_toggle(self) -> None:
        if self._rail:
            x = round((self.width() - self.toggle_button.width()) / 2.0)
            y = 58
        else:
            x = self.width() - 16 - self.toggle_button.width()
            y = 62
        self.toggle_button.move(x, y)
        self.toggle_button.raise_()

    def _progress(self, width: float) -> float:
        return max(0.0, min(1.0, (width - RAIL_WIDTH) / (EXPANDED_WIDTH - RAIL_WIDTH)))

    def _apply_width(self, width: float) -> None:
        self._width = width
        self.setFixedWidth(max(1, round(width)))
        progress = self._progress(width)
        margin = round(_mix(12.0, 16.0, progress))
        self._layout.setContentsMargins(margin, 20, margin, 16)
        header_margin = round(_mix(6.0, 2.0, progress))
        self._header_layout.setContentsMargins(header_margin, 0, header_margin, 0)

        alpha = max(0.0, min(1.0, (progress - _LABEL_START) / _LABEL_SPAN))
        for button in self._nav_buttons:
            button.set_label_alpha(alpha)
        show_text = progress > 0.42
        for _index, section in self._section_labels:
            section.setVisible(show_text)
        self._brand_text.setVisible(show_text)
        self.version_chip.setVisible(show_text)
        self.footer.setVisible(show_text)
        self.status_pill.set_rail(progress < 0.42)
        self.refresh_button.setText(escape_mnemonic("Refresh") if show_text else "")
        self.refresh_button.setProperty("rail", not show_text)
        style = self.refresh_button.style()
        if style is not None:
            style.unpolish(self.refresh_button)
            style.polish(self.refresh_button)
        self._place_toggle()
        if not self._setting_up:
            self._sync_pill(animate=False)
        self.update()

    def set_rail(self, rail: bool, *, animated: bool = True) -> None:
        if rail == self._rail and not animated:
            return
        changed = rail != self._rail
        self._rail = rail
        self.toggle_button.set_collapsed(rail, animated=animated)
        if self._width_anim is not None:
            self._width_anim.stop()
            self._width_anim = None
        target = float(RAIL_WIDTH if rail else EXPANDED_WIDTH)
        if not animated or not animations_enabled():
            self._apply_width(target)
        else:
            animation = QVariantAnimation(self)
            animation.setStartValue(float(self.width()))
            animation.setEndValue(target)
            animation.setDuration(300)
            animation.setEasingCurve(QEasingCurve(QEasingCurve.Type.OutCubic))
            animation.valueChanged.connect(lambda value: self._apply_width(float(value)))
            animation.start()
            self._width_anim = animation
        if changed:
            self.railChanged.emit(rail)

    def toggle_rail(self) -> None:
        self.set_rail(not self._rail)

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._place_toggle()

    def showEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        super().showEvent(event)
        self._sync_pill(animate=False)

    # -- active pill -------------------------------------------------------
    def active_index(self) -> int:
        for index, button in enumerate(self._nav_buttons):
            if button.isChecked():
                return index
        return -1

    def _target_for(self, index: int) -> QRectF:
        if not 0 <= index < len(self._nav_buttons):
            return QRectF()
        button = self._nav_buttons[index]
        if not button.isVisible() or button.width() <= 0:
            return QRectF()
        top_left = button.mapTo(self, button.rect().topLeft())
        return QRectF(top_left.x(), top_left.y(), button.width(), button.height())

    def _sync_pill(self, *, animate: bool) -> None:
        target = self._target_for(self.active_index())
        if self._pill_anim is not None:
            self._pill_anim.stop()
            self._pill_anim = None
        if not animate or not animations_enabled() or self._pill.isNull() or target.isNull():
            self._pill = QRectF(target)
            self.update()
            return
        animation = QVariantAnimation(self)
        animation.setStartValue(QRectF(self._pill))
        animation.setEndValue(QRectF(target))
        animation.setDuration(380)
        animation.setEasingCurve(_out_back(1.12))
        animation.valueChanged.connect(self._on_pill_step)
        animation.start()
        self._pill_anim = animation

    def _on_pill_step(self, value: object) -> None:
        if isinstance(value, QRectF):
            self._pill = value
            self.update()

    def set_active(self, index: int, *, animate: bool = True) -> None:
        """Glide the highlight to entry *index*."""
        self._sync_pill(animate=animate)

    def pill_rect(self) -> QRectF:
        """Current geometry of the sliding highlight (empty when none is active)."""
        return QRectF(self._pill)

    def _on_nav_toggled(self, _button: object, checked: bool) -> None:
        if self._setting_up or not checked:
            return
        self._sync_pill(animate=True)

    # -- painting ----------------------------------------------------------
    def paintEvent(self, event: QPaintEvent) -> None:
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        # Section captions disappear in rail mode; keep a faint divider there.
        if self._progress(self._width) < 0.35:
            painter.setPen(QPen(QColor(theme.BORDER_SOFT), 1.0))
            for _index, section in self._section_labels:
                if section.isVisible():
                    continue
                y = section.mapTo(self, section.rect().center()).y()
                painter.drawLine(QPointF(24, y), QPointF(self.width() - 24, y))

        if self._pill.isNull() or self._pill.width() <= 0:
            painter.end()
            return
        pill = self._pill
        radius = 12.0
        gradient = QLinearGradient(pill.topLeft(), pill.topRight())
        accent = QColor(theme.ACCENT)
        accent.setAlphaF(0.20)
        soft = QColor(theme.ACCENT)
        soft.setAlphaF(0.09)
        gradient.setColorAt(0.0, accent)
        gradient.setColorAt(1.0, soft)
        border = QColor(theme.ACCENT)
        border.setAlphaF(0.36)
        painter.setPen(QPen(border, 1.0))
        painter.setBrush(QBrush(gradient))
        painter.drawRoundedRect(pill.adjusted(0.5, 0.5, -0.5, -0.5), radius, radius)

        # A short accent bar marks the active entry, like the rounded edge pill.
        bar = QRectF(pill.left() + 1.0, pill.center().y() - 9.0, 3.0, 18.0)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(theme.ACCENT))
        painter.drawRoundedRect(bar, 1.5, 1.5)
        painter.end()
