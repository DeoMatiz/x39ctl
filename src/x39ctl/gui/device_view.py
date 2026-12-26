"""Photo view of the mouse with a top/side switch and clickable buttons."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QMouseEvent, QPainter, QPaintEvent, QPen, QPixmap
from PySide6.QtWidgets import QButtonGroup, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from . import theme
from .painters import animations_enabled
from .widgets import Card

_ASSETS = Path(__file__).with_name("assets")

#: Offset of the cropped top photo inside the original 1000x1000 picture.
_TOP_ORIGIN = (223, 27)

#: Button hotspots as (token, caption, centre x, centre y, width, height) in photo pixels.
_TOP_SPOTS = tuple(
    (token, caption, x - _TOP_ORIGIN[0], y - _TOP_ORIGIN[1], w, h)
    for token, caption, x, y, w, h in (
        ("main:1", "ЛКМ", 400, 300, 74, 74),
        ("main:2", "ПКМ", 610, 300, 74, 74),
        ("main:3", "Колесо", 500, 275, 66, 130),
        ("main:4", "Fire", 305, 258, 50, 108),
        ("main:5", "DPI +", 503, 424, 52, 46),
        ("main:6", "DPI -", 503, 476, 52, 46),
    )
)
_SIDE_SPOTS = tuple(
    (f"side:{row * 3 + col + 1}", str(row * 3 + col + 1), x, y, 31, 29)
    for row, y in enumerate((254, 286, 326, 362))
    for col, x in enumerate((69, 104, 140))
)


class MouseCanvas(QWidget):
    """Paints one of the two photos and animates the turn between them."""

    buttonActivated = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumSize(220, 380)
        self.setMouseTracking(True)
        self._pixmaps = {
            "top": QPixmap(str(_ASSETS / "mouse_top.png")),
            "side": QPixmap(str(_ASSETS / "mouse_side.png")),
        }
        self.view = "top"
        self._previous = "top"
        self._progress = 1.0
        self._selected = ""
        self._hovered = ""
        self._animation = QVariantAnimation(self)
        self._animation.setStartValue(0.0)
        self._animation.setEndValue(1.0)
        self._animation.setDuration(620)
        self._animation.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self._animation.valueChanged.connect(self._step)

    def _step(self, value: object) -> None:
        self._progress = float(value)  # type: ignore[arg-type]
        self.update()

    def set_view(self, view: str) -> None:
        if view == self.view:
            return
        self._animation.stop()
        self._previous, self.view = self.view, view
        self._hovered = ""
        if animations_enabled():
            self._progress = 0.0
            self._animation.start()
        else:
            self._progress = 1.0
        self.update()

    def set_selected(self, token: str) -> None:
        self._selected = token
        self.update()

    def _frame(self, view: str) -> tuple[float, float, float]:
        """Scale and top-left corner that fit the photo into the widget."""
        pixmap = self._pixmaps[view]
        scale = min((self.width() - 16) / pixmap.width(), (self.height() - 16) / pixmap.height())
        return (
            scale,
            (self.width() - pixmap.width() * scale) / 2,
            (self.height() - pixmap.height() * scale) / 2,
        )

    def spot_rect(self, token: str) -> QRectF:
        """Widget rectangle of a button on the current view (empty if not shown)."""
        scale, left, top = self._frame(self.view)
        for name, _caption, x, y, w, h in _SIDE_SPOTS if self.view == "side" else _TOP_SPOTS:
            if name == token:
                return QRectF(left + (x - w / 2) * scale, top + (y - h / 2) * scale, w * scale, h * scale)
        return QRectF()

    def _spot_at(self, point: QPointF) -> str:
        if self._progress < 1.0:
            return ""
        for spot in _SIDE_SPOTS if self.view == "side" else _TOP_SPOTS:
            if self.spot_rect(spot[0]).contains(point):
                return spot[0]
        return ""

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        token = self._spot_at(event.position())
        if token != self._hovered:
            self._hovered = token
            self.setCursor(Qt.CursorShape.PointingHandCursor if token else Qt.CursorShape.ArrowCursor)
            captions = {s[0]: s[1] for s in _TOP_SPOTS + _SIDE_SPOTS}
            self.setToolTip(captions.get(token, ""))
            self.update()

    def leaveEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        self._hovered = ""
        self.update()
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        token = self._spot_at(event.position())
        if token and event.button() == Qt.MouseButton.LeftButton:
            self.set_selected(token)
            self.buttonActivated.emit(token)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        # First half: the old photo turns edge-on; second half: the new one turns in.
        first = self._progress < 0.5
        view = self._previous if first else self.view
        turn = 1 - self._progress * 2 if first else self._progress * 2 - 1
        scale = self._frame(view)[0]
        pixmap = self._pixmaps[view]
        width, height = pixmap.width() * scale, pixmap.height() * scale
        painter.save()
        painter.translate(self.width() / 2 + (1 - turn) * (-36 if first else 36), self.height() / 2)
        painter.scale(0.25 + 0.75 * turn, 0.94 + 0.06 * turn)
        painter.setOpacity(turn)
        painter.drawPixmap(QRectF(-width / 2, -height / 2, width, height), pixmap, QRectF(pixmap.rect()))
        painter.restore()
        if self._progress >= 1.0:
            for spot in _SIDE_SPOTS if view == "side" else _TOP_SPOTS:
                token = spot[0]
                active = token == self._selected
                if not (active or token == self._hovered or view == "side"):
                    continue
                color = QColor(theme.ACCENT)
                color.setAlpha(255 if active else (190 if token == self._hovered else 70))
                painter.setPen(QPen(color, 2 if active else 1.2))
                fill = QColor(theme.ACCENT)
                fill.setAlpha(80 if active else (35 if token == self._hovered else 0))
                painter.setBrush(fill)
                painter.drawRoundedRect(self.spot_rect(token), 6, 6)
        painter.end()


class DeviceView(Card):
    """Card with the photo and the two view switch buttons."""

    buttonActivated = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent=parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        row = QHBoxLayout()
        row.addStretch(1)
        self.view_buttons: dict[str, QPushButton] = {}
        group = QButtonGroup(self)
        for view, title in (("top", "Вид сверху"), ("side", "Вид сбоку · 12 кнопок")):
            button = QPushButton(title)
            button.setCheckable(True)
            button.setProperty("chip", True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda _checked=False, v=view: self.set_view(v))
            group.addButton(button)
            self.view_buttons[view] = button
            row.addWidget(button)
        row.addStretch(1)
        self.view_buttons["top"].setChecked(True)
        layout.addLayout(row)
        self.canvas = MouseCanvas()
        self.canvas.buttonActivated.connect(self.buttonActivated)
        layout.addWidget(self.canvas, 1)
        caption = QLabel("E-YOOSO X-39 PRO  •  MMO GAMING MOUSE")
        caption.setProperty("role", "mono")
        caption.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(caption)

    def set_view(self, view: str) -> None:
        self.view_buttons[view].setChecked(True)
        self.canvas.set_view(view)

    def show_button(self, token: str) -> None:
        """Highlight a button, turning the mouse if it lives on the other side."""
        if token.startswith("side:"):
            self.set_view("side")
        elif token.startswith("main:"):
            self.set_view("top")
        self.canvas.set_selected(token)
