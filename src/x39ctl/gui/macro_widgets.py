"""Block-based macro editor widgets: the block list and the block dialog."""

from __future__ import annotations

from collections.abc import Sequence

from PySide6.QtCore import (
    QEasingCurve,
    QModelIndex,
    QPersistentModelIndex,
    QPointF,
    QRectF,
    QSize,
    Qt,
    QVariantAnimation,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QDropEvent,
    QFont,
    QFontMetricsF,
    QIcon,
    QKeyEvent,
    QPainter,
    QPaintEvent,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QGridLayout,
    QHBoxLayout,
    QListWidget,
    QListWidgetItem,
    QSpinBox,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QVBoxLayout,
    QWidget,
)

from ..macro import MacroEvent
from ..macro_blocks import (
    KEY_UP_MAP,
    MAX_DELAY_MS,
    MAX_MOVE_PX,
    MIN_MOVE_PX,
    MOUSE_UP_MAP,
    classify_event,
    delay_event,
    delay_units,
    key_down_event,
    key_press_events,
    key_up_event,
    mouse_click_events,
    mouse_down_event,
    mouse_up_event,
    move_event,
    signed_byte,
)
from . import theme
from .formatting import block_title_ru, hid_key_items, mouse_button_items
from .painters import animations_enabled
from .widgets import Card, Divider, make_button, make_label

#: Accent tint used by each block category (chrome stays on the single accent).
CATEGORY_COLORS: dict[str, str] = {
    "mouse": theme.ACCENT,
    "key": theme.CYAN,
    "move": theme.PURPLE,
    "delay": theme.YELLOW,
    "raw": theme.MUTED,
}

#: Human titles for the block kinds.
KIND_TITLES: dict[str, str] = {
    "mouse": "кнопка мыши",
    "key": "клавиша клавиатуры",
    "move": "движение курсора",
    "delay": "задержка",
    "raw": "сырое событие",
}

_KIND_SUBTITLES: dict[str, str] = {
    "mouse": (
        "Действие кнопки мыши. «Клик» отправляет нажатие и отпускание вместе, а "
        "«Только нажать» / «Только отпустить» позволяют сочетать кнопку с клавишами и движением."
    ),
    "key": (
        "Обычная клавиша клавиатуры (USB HID usage). Сочетается с кнопками мыши, "
        "движением курсора и задержками в любом порядке."
    ),
    "move": (
        "Перемещение курсора относительно текущей позиции. Каждая ось — знаковое расстояние "
        "от -128 до 127 px; положительный X — вправо, положительный Y — вниз."
    ),
    "delay": "Ожидание перед следующим блоком. Мышь хранит задержки с шагом 10 мс (Map 6).",
    "raw": "Правка сырого события из 3 байт MAP:LO:HI, если тип блока не распознан.",
}

_MONO_FAMILIES = ["Cascadia Mono", "Consolas", "SF Mono", "DejaVu Sans Mono", "monospace"]


# --------------------------------------------------------------------------- #
# Painted glyphs
# --------------------------------------------------------------------------- #
def _draw_glyph(painter: QPainter, kind: str, rect: QRectF, color: QColor) -> None:
    """Draw a small line glyph for *kind* centred in *rect* (designed for 28 px)."""
    center = rect.center()
    cx, cy = center.x(), center.y()
    scale = min(rect.width(), rect.height()) / 28.0

    def point(dx: float, dy: float) -> QPointF:
        return QPointF(cx + dx * scale, cy + dy * scale)

    pen = QPen(color, max(1.2, 1.7 * scale))
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)

    if kind == "mouse":
        painter.drawRoundedRect(
            QRectF(cx - 5.4 * scale, cy - 7.6 * scale, 10.8 * scale, 15.2 * scale),
            5.0 * scale,
            5.0 * scale,
        )
        painter.drawLine(point(0, -7.4), point(0, -1.0))
        painter.drawLine(point(-5.2, -1.0), point(5.2, -1.0))
        # Filled left button so the tile reads as a mouse-button block.
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color)
        painter.drawRoundedRect(
            QRectF(cx - 4.6 * scale, cy - 6.8 * scale, 4.0 * scale, 5.2 * scale),
            2.0 * scale,
            2.0 * scale,
        )
    elif kind == "key":
        painter.drawRoundedRect(
            QRectF(cx - 7.4 * scale, cy - 6.2 * scale, 14.8 * scale, 12.4 * scale),
            3.2 * scale,
            3.2 * scale,
        )
        painter.drawLine(point(-2.8, -1.6), point(2.8, -1.6))
        painter.drawLine(point(0, -1.6), point(0, 2.8))
        painter.drawLine(point(-2.4, 2.8), point(2.4, 2.8))
    elif kind == "move":
        painter.drawLine(point(-7.6, 0), point(7.6, 0))
        painter.drawLine(point(-7.6, 0), point(-4.4, -2.8))
        painter.drawLine(point(-7.6, 0), point(-4.4, 2.8))
        painter.drawLine(point(7.6, 0), point(4.4, -2.8))
        painter.drawLine(point(7.6, 0), point(4.4, 2.8))
        painter.drawLine(point(0, -7.6), point(0, 7.6))
        painter.drawLine(point(0, -7.6), point(-2.8, -4.4))
        painter.drawLine(point(0, -7.6), point(2.8, -4.4))
        painter.drawLine(point(0, 7.6), point(-2.8, 4.4))
        painter.drawLine(point(0, 7.6), point(2.8, 4.4))
    elif kind == "delay":
        painter.drawEllipse(center, 6.8 * scale, 6.8 * scale)
        painter.drawLine(point(0, 0), point(0, -4.0))
        painter.drawLine(point(0, 0), point(3.2, 1.8))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color)
        painter.drawEllipse(center, 1.3 * scale, 1.3 * scale)
    else:
        painter.drawLine(point(-2.2, -4.2), point(-6.2, 0))
        painter.drawLine(point(-6.2, 0), point(-2.2, 4.2))
        painter.drawLine(point(2.2, -4.2), point(6.2, 0))
        painter.drawLine(point(6.2, 0), point(2.2, 4.2))


def block_badge_icon(kind: str, size: int = 16) -> QIcon:
    """Tinted rounded tile with the category glyph, for add buttons and lists."""
    ratio = 2
    pixmap = QPixmap(size * ratio, size * ratio)
    pixmap.setDevicePixelRatio(ratio)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    rect = QRectF(0.5, 0.5, size - 1.0, size - 1.0)
    accent = QColor(CATEGORY_COLORS.get(kind, theme.MUTED))
    tint = QColor(accent)
    tint.setAlphaF(0.2)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(tint)
    painter.drawRoundedRect(rect, size * 0.28, size * 0.28)
    _draw_glyph(painter, kind, rect, accent)
    painter.end()
    return QIcon(pixmap)


# --------------------------------------------------------------------------- #
# Block list
# --------------------------------------------------------------------------- #
class MacroBlockDelegate(QStyledItemDelegate):
    """Paints every event as a rounded block with a tinted glyph tile."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._glow_row = -1
        self._glow = 0.0
        self._animation = QVariantAnimation(self)
        self._animation.setDuration(460)
        self._animation.setStartValue(1.0)
        self._animation.setEndValue(0.0)
        self._animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._animation.valueChanged.connect(self._on_step)

    def flash(self, row: int) -> None:
        """Briefly highlight *row* after a block was added or edited."""
        if not animations_enabled():
            self._glow_row = -1
            self._glow = 0.0
            self._repaint()
            return
        self._glow_row = row
        self._animation.stop()
        self._animation.setStartValue(1.0)
        self._animation.setEndValue(0.0)
        self._animation.start()

    def _on_step(self, value: object) -> None:
        self._glow = float(value)  # type: ignore[arg-type]
        self._repaint()

    def _repaint(self) -> None:
        parent = self.parent()
        if isinstance(parent, QWidget):
            parent.update()

    def sizeHint(self, option: QStyleOptionViewItem, index: QModelIndex | QPersistentModelIndex) -> QSize:
        return QSize(220, 48)

    def paint(
        self,
        painter: QPainter,
        option: QStyleOptionViewItem,
        index: QModelIndex | QPersistentModelIndex,
    ) -> None:
        data = index.data(Qt.ItemDataRole.UserRole)
        if not isinstance(data, tuple) or len(data) != 3:
            super().paint(painter, option, index)
            return
        event = MacroEvent(int(data[0]), int(data[1]), int(data[2]))
        info = classify_event(event)
        enabled = bool(option.state & QStyle.StateFlag.State_Enabled)
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        hovered = bool(option.state & QStyle.StateFlag.State_MouseOver)

        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(option.rect).adjusted(1.0, 2.0, -1.0, -2.0)
        if selected:
            background, border, border_width = theme.CARD_ACTIVE, theme.ACCENT, 1.3
        elif hovered:
            background, border, border_width = theme.CARD_HOVER, "#3A4150", 1.0
        else:
            background, border, border_width = theme.SURFACE, theme.BORDER_SOFT, 1.0
        if not enabled:
            background = theme.SURFACE
        painter.setPen(QPen(QColor(border), border_width))
        painter.setBrush(QColor(background))
        painter.drawRoundedRect(rect, 12.0, 12.0)

        if self._glow > 0.0 and index.row() == self._glow_row and enabled:
            glow = QColor(theme.ACCENT)
            glow.setAlphaF(0.22 * self._glow)
            painter.setPen(QPen(glow, 1.6))
            painter.setBrush(glow)
            painter.drawRoundedRect(rect, 12.0, 12.0)

        accent = QColor(CATEGORY_COLORS.get(info.category, theme.MUTED))
        if not enabled:
            accent = QColor(theme.DIM)
        tile = QRectF(rect.left() + 10.0, rect.center().y() - 14.0, 28.0, 28.0)
        tint = QColor(accent)
        tint.setAlphaF(0.16)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(tint)
        painter.drawRoundedRect(tile, 8.0, 8.0)
        _draw_glyph(painter, info.category, tile, accent)

        hex_text = event.hex
        mono = QFont(option.font)
        mono.setFamilies(_MONO_FAMILIES)
        mono.setPointSizeF(8.5)
        hex_width = QFontMetricsF(mono).horizontalAdvance(hex_text)
        right = rect.right() - 12.0
        painter.setFont(mono)
        painter.setPen(QColor(theme.DIM if enabled else "#62606B"))
        painter.drawText(
            QRectF(right - hex_width - 2.0, rect.top(), hex_width + 2.0, rect.height()),
            int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
            hex_text,
        )

        title = QFont(option.font)
        title.setPointSizeF(10.0)
        title.setWeight(QFont.Weight.DemiBold)
        metrics = QFontMetricsF(title)
        left = tile.right() + 12.0
        title_width = max(10.0, right - hex_width - 14.0 - left)
        elided = metrics.elidedText(block_title_ru(event), Qt.TextElideMode.ElideRight, title_width)
        painter.setFont(title)
        painter.setPen(QColor(theme.TEXT if enabled else "#6A6873"))
        painter.drawText(
            QRectF(left, rect.top(), title_width, rect.height()),
            int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
            elided,
        )
        painter.restore()


class MacroBlockList(QListWidget):
    """Reorderable list of macro event blocks with double-click editing."""

    editRequested = Signal(int)
    deleteRequested = Signal(int)
    orderChanged = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._delegate = MacroBlockDelegate(self)
        self.setItemDelegate(self._delegate)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDropIndicatorShown(True)
        self.setMouseTracking(True)
        self.setUniformItemSizes(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setSpacing(2)
        self.setMinimumHeight(164)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setToolTip(
            "Двойной клик по блоку — изменить. Перетаскивайте блоки или используйте "
            "Ctrl+Up / Ctrl+Down для изменения порядка."
        )
        self.itemDoubleClicked.connect(self._on_double_clicked)

    # -- model helpers -----------------------------------------------------
    def events(self) -> list[MacroEvent]:
        """Current events in display order."""
        out: list[MacroEvent] = []
        for row in range(self.count()):
            item = self.item(row)
            data = item.data(Qt.ItemDataRole.UserRole) if item is not None else None
            if isinstance(data, tuple) and len(data) == 3:
                out.append(MacroEvent(int(data[0]), int(data[1]), int(data[2])))
        return out

    def set_events(self, events: Sequence[MacroEvent]) -> None:
        """Replace every item without emitting selection/order signals."""
        blocked = self.blockSignals(True)
        try:
            self.clear()
            for event in events:
                item = QListWidgetItem()
                item.setData(Qt.ItemDataRole.UserRole, (event.map, event.data_lo, event.data_hi))
                item.setToolTip(
                    f"{block_title_ru(event)}\nСырое событие {event.map}:{event.data_lo}:{event.data_hi}"
                    " · двойной клик — изменить"
                )
                item.setFlags(
                    Qt.ItemFlag.ItemIsSelectable
                    | Qt.ItemFlag.ItemIsEnabled
                    | Qt.ItemFlag.ItemIsDragEnabled
                    | Qt.ItemFlag.ItemIsDropEnabled
                )
                self.addItem(item)
        finally:
            self.blockSignals(blocked)
        self.viewport().update()

    def sizeHint(self) -> QSize:
        return QSize(220, 164)

    def current_row(self) -> int:
        return int(self.currentRow())

    def select_row(self, row: int, *, flash: bool = False) -> None:
        """Select *row* (clamped to the list) and optionally play the glow."""
        if self.count() == 0:
            return
        row = max(0, min(self.count() - 1, row))
        self.setCurrentRow(row)
        item = self.item(row)
        if item is not None:
            self.scrollToItem(item)
        if flash:
            self._delegate.flash(row)

    # -- events ------------------------------------------------------------
    def _on_double_clicked(self, item: QListWidgetItem) -> None:
        row = self.row(item)
        if row >= 0:
            self.editRequested.emit(row)

    def _move_row(self, row: int, target: int) -> bool:
        """Swap the item at *row* with *target* and keep it current/selected."""
        if not 0 <= row < self.count() or not 0 <= target < self.count():
            return False
        blocked = self.blockSignals(True)
        try:
            item = self.takeItem(row)
            if item is not None:
                self.insertItem(target, item)
        finally:
            self.blockSignals(blocked)
        self.select_row(target)
        self.orderChanged.emit()
        return True

    def keyPressEvent(self, event: QKeyEvent) -> None:
        row = self.currentRow()
        key = event.key()
        if row >= 0 and key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.editRequested.emit(row)
            event.accept()
            return
        if row >= 0 and key == Qt.Key.Key_Delete:
            self.deleteRequested.emit(row)
            event.accept()
            return
        if (
            row >= 0
            and event.modifiers() & Qt.KeyboardModifier.ControlModifier
            and key in (Qt.Key.Key_Up, Qt.Key.Key_Down)
        ):
            target = row + (-1 if key == Qt.Key.Key_Up else 1)
            self._move_row(row, target)
            event.accept()
            return
        super().keyPressEvent(event)

    def dropEvent(self, event: QDropEvent) -> None:
        super().dropEvent(event)
        self.orderChanged.emit()

    def paintEvent(self, event: QPaintEvent) -> None:
        super().paintEvent(event)
        if self.count() > 0:
            return
        painter = QPainter(self.viewport())
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QColor(theme.DIM if self.isEnabled() else "#5E5C66"))
        font = QFont(self.font())
        font.setPointSizeF(10.0)
        painter.setFont(font)
        rect = QRectF(self.viewport().rect()).adjusted(20.0, 0.0, -20.0, 0.0)
        painter.drawText(
            rect,
            int(Qt.AlignmentFlag.AlignCenter),
            "Блоков пока нет.\nДобавьте кнопку мыши, клавишу, движение или задержку выше.",
        )
        painter.end()


# --------------------------------------------------------------------------- #
# Block dialog
# --------------------------------------------------------------------------- #
class BlockDialog(QDialog):
    """Editor for one block: a mouse/key action, a move, a delay or a raw event.

    A Click on a mouse button or keyboard key expands to ``down [delay] up``;
    Hold down and Release produce single events so a button can be held while
    the cursor moves or keys are pressed, then released later.
    """

    def __init__(
        self,
        kind: str,
        event: MacroEvent | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        if kind not in KIND_TITLES:
            raise ValueError(f"unknown macro block kind: {kind!r}")
        self.kind = kind
        self.source_event = event
        self._events: list[MacroEvent] = []
        verb = "Изменить" if event is not None else "Добавить"
        self.setWindowTitle(f"{verb}: {KIND_TITLES[kind]}")
        self.setModal(True)
        self.setMinimumWidth(470)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.setSpacing(12)
        layout.addWidget(make_label("БЛОК МАКРОСА", "overline"))
        layout.addWidget(make_label(f"{verb}: {KIND_TITLES[kind]}", "h2"))
        layout.addWidget(make_label(_KIND_SUBTITLES[kind], "muted", wrap=True))
        layout.addWidget(Divider())

        self.target_combo: QComboBox | None = None
        self.action_combo: QComboBox | None = None
        self.hold_spin: QSpinBox | None = None
        self.x_spin: QSpinBox | None = None
        self.y_spin: QSpinBox | None = None
        self.ms_spin: QSpinBox | None = None
        self.map_spin: QSpinBox | None = None
        self.lo_spin: QSpinBox | None = None
        self.hi_spin: QSpinBox | None = None

        if kind in ("mouse", "key"):
            layout.addLayout(self._build_target(kind, event))
        elif kind == "move":
            layout.addLayout(self._build_move(event))
        elif kind == "delay":
            layout.addLayout(self._build_delay(event))
        else:
            layout.addLayout(self._build_raw(event))

        preview_card = Card(soft=True, parent=self)
        preview_layout = QVBoxLayout(preview_card)
        preview_layout.setContentsMargins(13, 10, 13, 10)
        preview_layout.setSpacing(4)
        preview_layout.addWidget(make_label("ПРЕДПРОСМОТР", "eyebrow"))
        self.preview_label = make_label("", "muted", wrap=True)
        preview_layout.addWidget(self.preview_label)
        layout.addWidget(preview_card)

        buttons = QHBoxLayout()
        buttons.setContentsMargins(0, 0, 0, 0)
        buttons.setSpacing(8)
        self.cancel_button = make_button("Отмена", variant="ghost", parent=self)
        self.ok_button = make_button(
            "Добавить блок" if event is None else "Сохранить блок", variant="primary", parent=self
        )
        self.ok_button.setDefault(True)
        self.ok_button.setAutoDefault(True)
        self.cancel_button.clicked.connect(self.reject)
        self.ok_button.clicked.connect(self._accept)
        buttons.addStretch(1)
        buttons.addWidget(self.cancel_button)
        buttons.addWidget(self.ok_button)
        layout.addLayout(buttons)

        self._sync_enabled()
        self._update_preview()

    # -- builders ----------------------------------------------------------
    def _build_target(self, kind: str, event: MacroEvent | None) -> QGridLayout:
        form = QGridLayout()
        form.setContentsMargins(0, 2, 0, 2)
        form.setHorizontalSpacing(12)
        form.setVerticalSpacing(10)

        combo = QComboBox(self)
        combo.setMaxVisibleItems(16)
        if kind == "mouse":
            form.addWidget(make_label("КНОПКА", "eyebrow"), 0, 0)
            for code, name in mouse_button_items():
                combo.addItem(name, code)
            if event is not None and combo.findData(event.data_lo) < 0:
                combo.addItem(f"Кнопка 0x{event.data_lo:02X}", event.data_lo)
            if event is not None:
                combo.setCurrentIndex(max(0, combo.findData(event.data_lo)))
            combo.setToolTip("Кнопка мыши, которую отправляет этот блок")
        else:
            form.addWidget(make_label("КЛАВИША", "eyebrow"), 0, 0)
            for usage, name in hid_key_items():
                combo.addItem(name, usage)
                combo.setItemData(combo.count() - 1, f"HID usage 0x{usage:02X}", Qt.ItemDataRole.ToolTipRole)
            if event is not None and combo.findData(event.data_lo) < 0:
                combo.addItem(f"Usage 0x{event.data_lo:02X}", event.data_lo)
            if event is not None:
                combo.setCurrentIndex(max(0, combo.findData(event.data_lo)))
            combo.setToolTip("Клавиша клавиатуры (USB HID usage), которую отправляет этот блок")
        combo.setMinimumContentsLength(20)
        combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.target_combo = combo
        form.addWidget(combo, 0, 1)

        form.addWidget(make_label("ДЕЙСТВИЕ", "eyebrow"), 1, 0)
        action = QComboBox(self)
        action.addItem("Клик \u00b7 нажать, пауза, отпустить", "click")
        action.addItem("Только нажать", "down")
        action.addItem("Только отпустить", "up")
        if event is not None:
            up_map = MOUSE_UP_MAP if kind == "mouse" else KEY_UP_MAP
            action.setCurrentIndex(2 if event.map == up_map else 1)
        action.setToolTip(
            "Клик отправляет нажатие и отпускание вместе; «Только нажать» и «Только отпустить» "
            "позволяют держать кнопку, пока выполняются клавиши, движение или задержки."
        )
        self.action_combo = action
        form.addWidget(action, 1, 1)

        form.addWidget(make_label("УДЕРЖАНИЕ", "eyebrow"), 2, 0)
        hold = QSpinBox(self)
        hold.setRange(0, 10000)
        hold.setSingleStep(10)
        hold.setSuffix(" мс")
        hold.setSpecialValueText("Без паузы")
        hold.setAccelerated(True)
        hold.setKeyboardTracking(False)
        hold.setValue(0)
        hold.setToolTip("Дополнительная пауза между нажатием и отпусканием для клика (шаг 10 мс)")
        self.hold_spin = hold
        form.addWidget(hold, 2, 1)
        form.setColumnStretch(1, 1)

        combo.currentIndexChanged.connect(self._update_preview)
        action.currentIndexChanged.connect(self._on_action_changed)
        hold.valueChanged.connect(self._update_preview)
        return form

    def _build_move(self, event: MacroEvent | None) -> QGridLayout:
        is_move = event is not None and event.map == 2
        dx = signed_byte(event.data_lo) if event is not None and is_move else 20
        dy = signed_byte(event.data_hi) if event is not None and is_move else 0
        form = QGridLayout()
        form.setContentsMargins(0, 2, 0, 2)
        form.setHorizontalSpacing(10)
        form.setVerticalSpacing(10)

        form.addWidget(make_label("X", "eyebrow"), 0, 0)
        x_spin = QSpinBox(self)
        x_spin.setRange(MIN_MOVE_PX, MAX_MOVE_PX)
        x_spin.setSingleStep(5)
        x_spin.setSuffix(" px")
        x_spin.setValue(dx)
        x_spin.setAccelerated(True)
        x_spin.setKeyboardTracking(False)
        x_spin.setToolTip("По горизонтали: отрицательное — влево, положительное — вправо")
        x_spin.setMinimumWidth(118)
        self.x_spin = x_spin
        form.addWidget(x_spin, 0, 1)

        form.addWidget(make_label("Y", "eyebrow"), 0, 2)
        y_spin = QSpinBox(self)
        y_spin.setRange(MIN_MOVE_PX, MAX_MOVE_PX)
        y_spin.setSingleStep(5)
        y_spin.setSuffix(" px")
        y_spin.setValue(dy)
        y_spin.setAccelerated(True)
        y_spin.setKeyboardTracking(False)
        y_spin.setToolTip("По вертикали: отрицательное — вверх, положительное — вниз")
        y_spin.setMinimumWidth(118)
        self.y_spin = y_spin
        form.addWidget(y_spin, 0, 3)
        form.setColumnStretch(1, 1)
        form.setColumnStretch(3, 1)

        form.addWidget(make_label("НАПРАВЛЕНИЕ", "eyebrow"), 1, 0)
        directions = QHBoxLayout()
        directions.setContentsMargins(0, 0, 0, 0)
        directions.setSpacing(6)
        for label, x_value, y_value, tip in (
            ("\u2190 Влево", -20, 0, "Задать X = -20 px"),
            ("\u2192 Вправо", 20, 0, "Задать X = +20 px"),
            ("\u2191 Вверх", 0, -20, "Задать Y = -20 px"),
            ("\u2193 Вниз", 0, 20, "Задать Y = +20 px"),
        ):
            button = make_button(label, tooltip=f"{tip}, затем уточните значение спинбоксами", parent=self)
            button.clicked.connect(lambda _checked=False, xv=x_value, yv=y_value: self._set_move(xv, yv))
            directions.addWidget(button)
        directions.addStretch(1)
        form.addLayout(directions, 1, 1, 1, 3)

        x_spin.valueChanged.connect(self._update_preview)
        y_spin.valueChanged.connect(self._update_preview)
        return form

    def _build_delay(self, event: MacroEvent | None) -> QGridLayout:
        ms = event.delay_ms if event is not None and event.delay_ms is not None else 100
        form = QGridLayout()
        form.setContentsMargins(0, 2, 0, 2)
        form.setHorizontalSpacing(12)
        form.setVerticalSpacing(10)

        form.addWidget(make_label("ОЖИДАНИЕ", "eyebrow"), 0, 0)
        spin = QSpinBox(self)
        spin.setRange(0, MAX_DELAY_MS)
        spin.setSingleStep(10)
        spin.setSuffix(" мс")
        spin.setValue(ms)
        spin.setAccelerated(True)
        spin.setKeyboardTracking(False)
        spin.setMinimumWidth(140)
        spin.setToolTip("Задержка перед следующим блоком; мышь хранит её с шагом 10 мс")
        self.ms_spin = spin
        form.addWidget(spin, 0, 1)
        form.setColumnStretch(1, 1)

        form.addWidget(make_label("БЫСТРО", "eyebrow"), 1, 0)
        presets = QHBoxLayout()
        presets.setContentsMargins(0, 0, 0, 0)
        presets.setSpacing(6)
        for value in (10, 50, 100, 250, 500):
            chip = make_button(f"{value} мс", tooltip=f"Задать ожидание {value} мс", parent=self)
            chip.setProperty("chip", True)
            chip.clicked.connect(lambda _checked=False, preset=value: self._set_delay(preset))
            presets.addWidget(chip)
        presets.addStretch(1)
        form.addLayout(presets, 1, 1)

        spin.valueChanged.connect(self._update_preview)
        return form

    def _build_raw(self, event: MacroEvent | None) -> QGridLayout:
        values = (event.map, event.data_lo, event.data_hi) if event is not None else (1, 0, 0)
        form = QGridLayout()
        form.setContentsMargins(0, 2, 0, 2)
        form.setHorizontalSpacing(10)
        form.setVerticalSpacing(6)
        spins: list[QSpinBox] = []
        for column, (label, value) in enumerate(zip(("MAP", "LO", "HI"), values, strict=True)):
            form.addWidget(make_label(label, "eyebrow"), 0, column)
            spin = QSpinBox(self)
            spin.setRange(0, 255)
            spin.setValue(value)
            spin.setAlignment(Qt.AlignmentFlag.AlignCenter)
            spin.setKeyboardTracking(False)
            spin.setToolTip(f"Байт {label} (0..255)")
            form.addWidget(spin, 1, column)
            form.setColumnStretch(column, 1)
            spins.append(spin)
            spin.valueChanged.connect(self._update_preview)
        self.map_spin, self.lo_spin, self.hi_spin = spins
        return form

    # -- behaviour ---------------------------------------------------------
    def _set_move(self, x_value: int, y_value: int) -> None:
        if self.x_spin is not None:
            self.x_spin.setValue(x_value)
        if self.y_spin is not None:
            self.y_spin.setValue(y_value)

    def _set_delay(self, value: int) -> None:
        if self.ms_spin is not None:
            self.ms_spin.setValue(value)

    def _on_action_changed(self, _index: int = -1) -> None:
        self._sync_enabled()
        self._update_preview()

    def _sync_enabled(self) -> None:
        if self.action_combo is None or self.hold_spin is None:
            return
        self.hold_spin.setEnabled(self.action_combo.currentData() == "click")

    def events(self) -> list[MacroEvent]:
        """The events this dialog would insert, in order."""
        if self.kind == "mouse":
            return self._target_events(mouse=True)
        if self.kind == "key":
            return self._target_events(mouse=False)
        if self.kind == "move":
            assert self.x_spin is not None and self.y_spin is not None
            return [move_event(int(self.x_spin.value()), int(self.y_spin.value()))]
        if self.kind == "delay":
            assert self.ms_spin is not None
            return [delay_event(int(self.ms_spin.value()))]
        assert self.map_spin is not None and self.lo_spin is not None and self.hi_spin is not None
        return [MacroEvent(int(self.map_spin.value()), int(self.lo_spin.value()), int(self.hi_spin.value()))]

    def _target_events(self, *, mouse: bool) -> list[MacroEvent]:
        assert self.target_combo is not None and self.action_combo is not None and self.hold_spin is not None
        target = int(self.target_combo.currentData())
        action = str(self.action_combo.currentData())
        if mouse:
            if action == "down":
                return [mouse_down_event(target)]
            if action == "up":
                return [mouse_up_event(target)]
            return list(mouse_click_events(target, int(self.hold_spin.value())))
        if action == "down":
            return [key_down_event(target)]
        if action == "up":
            return [key_up_event(target)]
        return list(key_press_events(target, int(self.hold_spin.value())))

    def _accept(self) -> None:
        try:
            events = self.events()
        except ValueError as exc:
            self.preview_label.setText(f"Не удалось добавить блок: {exc}")
            return
        self._events = events
        self.accept()

    def _update_preview(self, *_args: object) -> None:
        if not hasattr(self, "preview_label"):
            return
        try:
            events = self.events()
        except (ValueError, AssertionError) as exc:
            self.preview_label.setText(f"Не удалось добавить блок: {exc}")
            return
        titles = " \u2192 ".join(block_title_ru(item) for item in events)
        if self.kind == "delay" and self.ms_spin is not None:
            requested = int(self.ms_spin.value())
            stored = events[0].delay_ms or 0
            text = f"Задержка {stored} мс  \u00b7  хранится как Map 6, {delay_units(requested)} \u00d7 10 мс"
            if requested != stored:
                text += f" (округлено с {requested} мс)"
            self.preview_label.setText(text)
        elif self.kind == "move":
            assert self.x_spin is not None and self.y_spin is not None
            dx, dy = int(self.x_spin.value()), int(self.y_spin.value())
            raw = events[0]
            self.preview_label.setText(
                f"X {dx:+d} px, Y {dy:+d} px  \u00b7  сырое событие {raw.map}:{raw.data_lo}:{raw.data_hi}"
            )
        elif self.kind == "raw":
            self.preview_label.setText(
                f"{titles}  \u00b7  сырое {events[0].map}:{events[0].data_lo}:{events[0].data_hi}"
            )
        else:
            self.preview_label.setText(titles)
