"""Custom-painted dropdown with a spring-animated popup and sliding highlight."""

from __future__ import annotations

import math

from PySide6.QtCore import (
    Property,
    QAbstractAnimation,
    QEasingCurve,
    QEvent,
    QPoint,
    QPointF,
    QPropertyAnimation,
    QRectF,
    QSize,
    Qt,
    QVariantAnimation,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QCursor,
    QEnterEvent,
    QFont,
    QFontMetricsF,
    QHideEvent,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPaintEvent,
    QPen,
)
from PySide6.QtWidgets import QApplication, QSizePolicy, QWidget

from . import theme
from .painters import animations_enabled

FIELD_HEIGHT = 36
FIELD_RADIUS = 10.0
FIELD_HOVER_BORDER = "#383A4A"

POPUP_MARGIN = 14
PANEL_RADIUS = 16.0
PANEL_PADDING = 6
ITEM_HEIGHT = 40
ROW_RADIUS = 12.0
MIN_POPUP_WIDTH = 180
POPUP_GAP = 4
SHADOW_RADIUS = 10
SHADOW_OFFSET = 4

OPEN_DURATION_MS = 420
STAGGER_MS = 35
HIGHLIGHT_DURATION_MS = 220
CHEVRON_DURATION_MS = 220


def _as_float(value: object) -> float:
    return float(value) if isinstance(value, (int, float)) else 0.0


class _DropdownPopup(QWidget):
    """Frameless translucent popup painted entirely with QPainter."""

    def __init__(self, owner: PopupDropdown) -> None:
        super().__init__(
            owner,
            Qt.WindowType.Popup
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.NoDropShadowWindowHint,
        )
        self.owner = owner
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    # -- geometry ----------------------------------------------------------
    def _panel_rect(self) -> QRectF:
        return QRectF(
            float(POPUP_MARGIN),
            float(POPUP_MARGIN),
            float(self.width() - 2 * POPUP_MARGIN),
            float(self.height() - 2 * POPUP_MARGIN),
        ).adjusted(0.5, 0.5, -0.5, -0.5)

    def _row_rect(self, index: float) -> QRectF:
        panel = self._panel_rect()
        return QRectF(
            panel.left() + PANEL_PADDING,
            panel.top() + PANEL_PADDING + index * ITEM_HEIGHT,
            panel.width() - 2 * PANEL_PADDING,
            float(ITEM_HEIGHT),
        )

    def item_center(self, index: int) -> QPoint:
        """Centre of row *index* in popup-local coordinates (used by tests)."""
        row = self._row_rect(float(index))
        return QPoint(int(row.center().x()), int(row.center().y()))

    def sync_geometry(self) -> None:
        owner = self.owner
        count = len(owner._items)
        panel_width = max(owner.width(), MIN_POPUP_WIDTH)
        panel_height = 2 * PANEL_PADDING + count * ITEM_HEIGHT
        self.resize(panel_width + 2 * POPUP_MARGIN, panel_height + 2 * POPUP_MARGIN)

        below = owner.mapToGlobal(QPoint(0, owner.height() + POPUP_GAP))
        anchor_x = below.x()
        anchor_y = below.y()
        screen = owner.screen() or QApplication.primaryScreen()
        if screen is not None:
            available = screen.availableGeometry()
            top = available.top()
            bottom = available.bottom() + 1
            left = available.left()
            right = available.right() + 1
            if anchor_y + panel_height > bottom:
                above = owner.mapToGlobal(QPoint(0, -POPUP_GAP)).y() - panel_height
                anchor_y = above if above >= top else max(top, bottom - panel_height)
            anchor_x = max(left, min(anchor_x, right - panel_width))
            anchor_y = max(top, min(anchor_y, bottom - panel_height))
        self.move(anchor_x - POPUP_MARGIN, anchor_y - POPUP_MARGIN)

    def _row_at(self, pos: QPointF) -> int:
        panel = self._panel_rect()
        if not panel.contains(pos):
            return -1
        inside_x = pos.x() - (panel.left() + PANEL_PADDING)
        if inside_x < 0.0 or inside_x > panel.width() - 2 * PANEL_PADDING:
            return -1
        offset_y = pos.y() - (panel.top() + PANEL_PADDING)
        if offset_y < 0.0:
            return -1
        index = int(offset_y // ITEM_HEIGHT)
        if index >= len(self.owner._items):
            return -1
        return index

    # -- events ------------------------------------------------------------
    def event(self, event: QEvent) -> bool:
        if event.type() == QEvent.Type.WindowDeactivate and self.isVisible():
            self.owner.hidePopup()
            return True
        return super().event(event)

    def hideEvent(self, event: QHideEvent) -> None:
        super().hideEvent(event)
        self.owner._handle_popup_hidden()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if not self.owner._hover_armed:
            # Windows can deliver a synthetic move for the cursor when the
            # popup appears under it; that is not the user hovering a row.
            if event.globalPosition().toPoint() == self.owner._hover_origin:
                event.accept()
                return
            self.owner._hover_armed = True
        index = self._row_at(event.position())
        if index >= 0:
            self.owner._set_highlight(index)
        event.accept()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            super().mousePressEvent(event)
            return
        if not self._panel_rect().contains(event.position()):
            self.owner.hidePopup()
        event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            index = self._row_at(event.position())
            if index >= 0:
                self.owner._select_from_popup(index)
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if self.owner._handle_open_key(event.key()):
            event.accept()
            return
        super().keyPressEvent(event)

    # -- painting ----------------------------------------------------------
    def _paint_shadow(self, painter: QPainter, panel: QRectF) -> None:
        painter.setPen(Qt.PenStyle.NoPen)
        for step in range(SHADOW_RADIUS, 0, -1):
            alpha = int(44 * (1.0 - step / (SHADOW_RADIUS + 1)) ** 2)
            if alpha <= 0:
                continue
            painter.setBrush(QColor(0, 0, 0, alpha))
            spread = float(step)
            rect = panel.adjusted(-spread, -spread + SHADOW_OFFSET, spread, spread + SHADOW_OFFSET)
            radius = PANEL_RADIUS + spread * 0.5
            painter.drawRoundedRect(rect, radius, radius)

    def _paint_check(self, painter: QPainter, row: QRectF) -> None:
        pen = QPen(QColor(theme.ACCENT), 1.8)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        cx = row.right() - 16.0
        cy = row.center().y()
        path = QPainterPath()
        path.moveTo(cx - 4.5, cy + 0.2)
        path.lineTo(cx - 1.3, cy + 3.3)
        path.lineTo(cx + 4.8, cy - 3.2)
        painter.drawPath(path)

    def paintEvent(self, event: QPaintEvent) -> None:
        owner = self.owner
        items = owner._items
        no_motion = not animations_enabled()
        raw = 1.0 if no_motion else owner._open_progress
        panel_alpha = max(0.0, min(1.0, raw))
        scale = 1.0 if no_motion else 0.92 + 0.08 * raw

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        panel = self._panel_rect()
        painter.save()
        painter.setOpacity(panel_alpha)
        painter.translate(panel.center().x(), panel.top())
        painter.scale(scale, scale)
        painter.translate(-panel.center().x(), -panel.top())

        self._paint_shadow(painter, panel)
        shape = QPainterPath()
        shape.addRoundedRect(panel, PANEL_RADIUS, PANEL_RADIUS)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(theme.CARD))
        painter.drawPath(shape)

        painter.save()
        painter.setClipPath(shape)

        def item_progress(index: int) -> float:
            if no_motion:
                return 1.0
            start = min(index * STAGGER_MS / OPEN_DURATION_MS, 0.7)
            local = max(0.0, min(1.0, (raw - start) / (1.0 - start)))
            return 1.0 - (1.0 - local) ** 3

        if items:
            position = max(0.0, min(float(len(items) - 1), owner._highlight_pos))
            low = math.floor(position)
            high = math.ceil(position)
            slide_progress = min(item_progress(low), item_progress(high))
            if slide_progress > 0.0:
                row = self._row_rect(position)
                painter.save()
                painter.setOpacity(panel_alpha * slide_progress)
                painter.setPen(QPen(QColor(theme.BORDER), 1.0))
                painter.setBrush(QColor(theme.CARD_HOVER))
                painter.drawRoundedRect(
                    row.adjusted(0.5, 0.5, -0.5, -0.5), ROW_RADIUS, ROW_RADIUS
                )
                painter.restore()

            base_font = QFont(self.font())
            base_font.setPixelSize(13)
            base_font.setWeight(QFont.Weight.DemiBold)
            selected_font = QFont(base_font)
            selected_font.setWeight(QFont.Weight.Bold)
            for index, (text, _data) in enumerate(items):
                progress = item_progress(index)
                if progress <= 0.0:
                    continue
                selected = index == owner._current
                font = selected_font if selected else base_font
                row = self._row_rect(float(index) + (1.0 - progress) * 8.0 / ITEM_HEIGHT)
                painter.save()
                painter.setOpacity(panel_alpha * progress)
                painter.setFont(font)
                painter.setPen(QColor(theme.ACCENT if selected else theme.TEXT))
                metrics = QFontMetricsF(font)
                text_width = max(0.0, row.width() - 12.0 - 30.0)
                elided = metrics.elidedText(text, Qt.TextElideMode.ElideRight, text_width)
                painter.drawText(
                    QRectF(row.left() + 12.0, row.top(), text_width, row.height()),
                    Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                    elided,
                )
                if selected:
                    self._paint_check(painter, row)
                painter.restore()

        painter.restore()
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(theme.BORDER), 1.0))
        painter.drawPath(shape)
        painter.restore()
        painter.end()


class PopupDropdown(QWidget):
    """Drop-in replacement for a read-only QComboBox with custom painting."""

    currentIndexChanged = Signal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._items: list[tuple[str, object]] = []
        self._current = -1
        self._hovered = False
        self._popup_open = False
        self._highlighted = -1
        self._highlight_pos = 0.0
        self._open_progress = 1.0
        self._chevron_angle = 0.0
        self._min_contents_length = 0
        self._size_adjust_policy: object = None
        self._hover_origin = QPoint()
        self._hover_armed = True

        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(FIELD_HEIGHT)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        self._popup = _DropdownPopup(self)

        self._open_anim = QVariantAnimation(self)
        self._open_anim.setDuration(OPEN_DURATION_MS)
        self._open_anim.setStartValue(0.0)
        self._open_anim.setEndValue(1.0)
        self._open_anim.setEasingCurve(QEasingCurve.Type.OutBack)
        self._open_anim.valueChanged.connect(self._on_open_value)
        self._open_anim.finished.connect(self._on_open_finished)

        self._highlight_anim = QVariantAnimation(self)
        self._highlight_anim.setDuration(HIGHLIGHT_DURATION_MS)
        self._highlight_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._highlight_anim.valueChanged.connect(self._on_highlight_value)

        self._chevron_anim = QPropertyAnimation(self, b"chevronAngle", self)
        self._chevron_anim.setDuration(CHEVRON_DURATION_MS)
        self._chevron_anim.setEasingCurve(QEasingCurve.Type.OutCubic)

    # -- size --------------------------------------------------------------
    def sizeHint(self) -> QSize:
        return QSize(200, FIELD_HEIGHT)

    def minimumSizeHint(self) -> QSize:
        return QSize(120, FIELD_HEIGHT)

    # -- data API ----------------------------------------------------------
    def addItem(self, text: str, userData: object = None) -> None:
        """Append an item. The first item silently becomes current (no signal)."""
        self._items.append((text, userData))
        if self._current < 0:
            self._current = 0
        if self._popup_open:
            self._popup.sync_geometry()
        self.update()

    def count(self) -> int:
        return len(self._items)

    @property
    def itemCount(self) -> int:
        return len(self._items)

    def itemText(self, index: int) -> str:
        if 0 <= index < len(self._items):
            return self._items[index][0]
        return ""

    def setItemText(self, index: int, text: str) -> None:
        if 0 <= index < len(self._items):
            self._items[index] = (text, self._items[index][1])
            if self._popup_open:
                self._popup.sync_geometry()
                self._popup.update()
            self.update()

    def currentIndex(self) -> int:
        return self._current if self._items else -1

    def setCurrentIndex(self, index: int) -> None:
        """Select *index* and emit currentIndexChanged only when it changes."""
        if not 0 <= index < len(self._items) or index == self._current:
            return
        self._current = index
        if self._popup_open:
            self._popup.update()
        self.update()
        self.currentIndexChanged.emit(index)

    def currentData(self) -> object:
        if 0 <= self._current < len(self._items):
            return self._items[self._current][1]
        return None

    def currentText(self) -> str:
        if 0 <= self._current < len(self._items):
            return self._items[self._current][0]
        return ""

    # -- QComboBox compatibility no-ops ------------------------------------
    def setMinimumContentsLength(self, characters: int) -> None:
        self._min_contents_length = max(0, characters)

    def setSizeAdjustPolicy(self, policy: object) -> None:
        self._size_adjust_policy = policy

    # -- popup control -----------------------------------------------------
    def isPopupOpen(self) -> bool:
        return self._popup_open

    def showPopup(self) -> None:
        if not self._items or self._current < 0 or self._popup_open:
            return
        self._popup_open = True
        self._highlighted = max(0, min(len(self._items) - 1, self._current))
        self._highlight_pos = float(self._highlighted)
        self._hover_origin = QCursor.pos()
        self._hover_armed = False
        self._highlight_anim.stop()
        self._popup.sync_geometry()

        self._open_anim.stop()
        if animations_enabled():
            self._open_progress = 0.0
            self._popup.show()
            self._popup.raise_()
            self._popup.setFocus(Qt.FocusReason.PopupFocusReason)
            self._open_anim.start()
        else:
            self._open_progress = 1.0
            self._popup.show()
            self._popup.raise_()
            self._popup.setFocus(Qt.FocusReason.PopupFocusReason)
        self._animate_chevron(180.0)
        self._popup.update()
        self.update()

    def hidePopup(self) -> None:
        was_open = self._popup_open
        if self._popup.isVisible():
            self._popup.hide()
        elif was_open:
            self._handle_popup_hidden()
        if was_open and self.isEnabled() and self.isVisible():
            self.setFocus(Qt.FocusReason.PopupFocusReason)

    def _handle_popup_hidden(self) -> None:
        if not self._popup_open:
            return
        self._popup_open = False
        self._open_anim.stop()
        self._highlight_anim.stop()
        self._open_progress = 1.0
        self._animate_chevron(0.0)
        self.update()

    def _select_from_popup(self, index: int) -> None:
        self.hidePopup()
        self.setCurrentIndex(index)

    def _set_highlight(self, index: int) -> None:
        if not self._items:
            return
        index = max(0, min(len(self._items) - 1, index))
        if index == self._highlighted:
            return
        self._highlighted = index
        target = float(index)
        self._highlight_anim.stop()
        if not animations_enabled():
            self._highlight_pos = target
            self._popup.update()
            return
        self._highlight_anim.setStartValue(self._highlight_pos)
        self._highlight_anim.setEndValue(target)
        self._highlight_anim.start()

    def _handle_open_key(self, key: int) -> bool:
        if not self._popup_open or not self._items:
            return False
        count = len(self._items)
        if key == Qt.Key.Key_Down:
            self._set_highlight(min(count - 1, max(0, self._highlighted) + 1))
            return True
        if key == Qt.Key.Key_Up:
            self._set_highlight(max(0, self._highlighted - 1))
            return True
        if key == Qt.Key.Key_Home:
            self._set_highlight(0)
            return True
        if key == Qt.Key.Key_End:
            self._set_highlight(count - 1)
            return True
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            index = self._highlighted
            if 0 <= index < count:
                self._select_from_popup(index)
            return True
        if key == Qt.Key.Key_Escape:
            self.hidePopup()
            return True
        return False

    # -- animation callbacks -----------------------------------------------
    def _on_open_value(self, value: object) -> None:
        self._open_progress = _as_float(value)
        self._popup.update()

    def _on_open_finished(self) -> None:
        if self._open_anim.state() == QAbstractAnimation.State.Stopped:
            self._open_progress = 1.0
            self._popup.update()

    def _on_highlight_value(self, value: object) -> None:
        self._highlight_pos = _as_float(value)
        self._popup.update()

    def _animate_chevron(self, target: float) -> None:
        self._chevron_anim.stop()
        if not animations_enabled() or abs(self._chevron_angle - target) < 0.01:
            self._set_chevron_angle(target)
            return
        self._chevron_anim.setStartValue(self._chevron_angle)
        self._chevron_anim.setEndValue(target)
        self._chevron_anim.start()

    def _get_chevron_angle(self) -> float:
        return self._chevron_angle

    def _set_chevron_angle(self, angle: float) -> None:
        self._chevron_angle = angle
        self.update()

    chevronAngle = Property(float, _get_chevron_angle, _set_chevron_angle)

    # -- widget events -----------------------------------------------------
    def changeEvent(self, event: QEvent) -> None:
        kind = event.type()
        if kind == QEvent.Type.EnabledChange:
            if not self.isEnabled() and self._popup_open:
                self._popup.hide()
            self.update()
        elif kind in (QEvent.Type.FocusIn, QEvent.Type.FocusOut):
            self.update()
        super().changeEvent(event)

    def enterEvent(self, event: QEnterEvent) -> None:
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event: QEvent) -> None:
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.setFocus(Qt.FocusReason.MouseFocusReason)
            if not self._popup_open:
                self.showPopup()
            event.accept()
            return
        super().mousePressEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        key = event.key()
        if self._popup_open:
            if self._handle_open_key(key):
                event.accept()
                return
            super().keyPressEvent(event)
            return
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space, Qt.Key.Key_Down):
            self.showPopup()
            event.accept()
            return
        super().keyPressEvent(event)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        rect = QRectF(self.rect()).adjusted(1.0, 1.0, -1.0, -1.0)
        enabled = self.isEnabled()

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(theme.DISABLED_BG if not enabled else theme.INPUT_BG))
        painter.drawRoundedRect(rect, FIELD_RADIUS, FIELD_RADIUS)

        if not enabled:
            border_color, border_width = theme.BORDER_SOFT, 1.0
        elif self.hasFocus():
            border_color, border_width = theme.ACCENT, 2.0
        elif self._hovered:
            border_color, border_width = FIELD_HOVER_BORDER, 1.0
        else:
            border_color, border_width = theme.BORDER, 1.0
        border = QPen(QColor(border_color), border_width)
        border.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(border)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(rect, FIELD_RADIUS, FIELD_RADIUS)

        text = self.currentText()
        if text:
            font = QFont(self.font())
            font.setPixelSize(13)
            font.setWeight(QFont.Weight.DemiBold)
            painter.setFont(font)
            painter.setPen(QColor(theme.DISABLED_TEXT if not enabled else theme.TEXT))
            metrics = QFontMetricsF(font)
            available = max(0.0, rect.width() - 11.0 - 30.0)
            elided = metrics.elidedText(text, Qt.TextElideMode.ElideRight, available)
            painter.drawText(
                QRectF(rect.left() + 11.0, rect.top(), available, rect.height()),
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                elided,
            )

        chevron = QPen(QColor(theme.DISABLED_TEXT if not enabled else theme.MUTED), 1.8)
        chevron.setCapStyle(Qt.PenCapStyle.RoundCap)
        chevron.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.save()
        painter.translate(rect.right() - 17.0, rect.center().y())
        painter.rotate(self._chevron_angle)
        painter.setPen(chevron)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        path = QPainterPath()
        path.moveTo(-4.5, -2.2)
        path.lineTo(0.0, 2.3)
        path.lineTo(4.5, -2.2)
        painter.drawPath(path)
        painter.restore()
        painter.end()
