"""Macros page: pick a physical button, build its macro and assign it in one step.

The firmware keeps macros in twenty shared memory cells ("slots") and each
button map entry points at one of them. That indirection is an implementation
detail: the user picks a button, edits its blocks and presses *Save & assign*;
the page allocates or reuses a cell automatically.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..device import Mouse
from ..macro import (
    MACRO_SLOT_COUNT,
    ButtonBinding,
    MacroBlock,
    MacroEvent,
    load_msmacro,
    parse_button,
)
from ..macro_blocks import classify_event
from ..protocol import PROFILE_COUNT
from . import theme
from .device_view import DeviceView
from .dropdown import PopupDropdown
from .formatting import binding_label_ru, button_name_ru, events_label
from .macro_widgets import BlockDialog, MacroBlockList, block_badge_icon
from .service import DeviceService, DeviceState, read_state
from .widgets import (
    Card,
    Divider,
    PageHeader,
    StatusTag,
    make_action,
    make_button,
    make_label,
)

#: Labels for every physical button entry (key = button token passed to the API).
BUTTON_LABELS: dict[str, str] = {
    "main:1": "Основная 1 \u00b7 левый клик",
    "main:2": "Основная 2 \u00b7 правый клик",
    "main:3": "Основная 3 \u00b7 клик колесом",
    "main:4": "Основная 4 \u00b7 кнопка Fire",
    "main:5": "Основная 5 \u00b7 DPI +",
    "main:6": "Основная 6 \u00b7 DPI -",
    "side:1": "Боковая 1 \u00b7 клавиша 1",
    "side:2": "Боковая 2 \u00b7 клавиша 2",
    "side:3": "Боковая 3 \u00b7 клавиша 3",
    "side:4": "Боковая 4 \u00b7 клавиша 4",
    "side:5": "Боковая 5 \u00b7 клавиша 5",
    "side:6": "Боковая 6 \u00b7 клавиша 6",
    "side:7": "Боковая 7 \u00b7 клавиша 7",
    "side:8": "Боковая 8 \u00b7 клавиша 8",
    "side:9": "Боковая 9 \u00b7 клавиша 9",
    "side:10": "Боковая 10 \u00b7 клавиша 0",
    "side:11": "Боковая 11 \u00b7 цифр. +",
    "side:12": "Боковая 12 \u00b7 цифр. -",
    "extra:1": "Доп. 1 \u00b7 прокрутка вверх (колесо)",
    "extra:2": "Доп. 2 \u00b7 прокрутка вниз (колесо)",
}

#: Short physical names for the button table (the part of ``BUTTON_LABELS`` before " · ").
SHORT_BUTTON_LABELS: dict[str, str] = {
    token: label.split(" \u00b7 ", 1)[0] for token, label in BUTTON_LABELS.items()
}

#: Foreground for table rows backed by a macro (legible on SURFACE, CARD and selected CARD_ACTIVE).
_MACRO_ACTION_COLOR = "#7FE9CF"

#: Button tokens in canonical hardware order (canonical IDs 1..20).
_BUTTON_TOKENS: tuple[str, ...] = tuple(
    f"{parse_button(button_id).group}:{parse_button(button_id).number}" for button_id in range(1, 21)
)

_EDITOR_PLACEHOLDER = (
    "Одно сырое событие в строке, например:\n"
    "129:1:0  левая кнопка нажата\n"
    "1:1:0    левая кнопка отпущена\n"
    "132:27:0 клавиша нажата (usage 0x1b = X)\n"
    "4:27:0   клавиша отпущена\n"
    "6:25:0   задержка 250 мс (Map 6 = 10 * (HI:LO) мс)"
)

_RAW_HINT = (
    "Каждая строка — одно сырое событие из 3 байт MAP:LO:HI (десятичные или 0x hex). "
    "Map 6 — задержка: 10 * (HI:LO) мс, поэтому 6:1:0 ждёт 10 мс. Если задержек нет, "
    "утилита производителя вставляет 10 мс после каждых четырёх событий."
)

_BUTTON1_WARNING = (
    "Основная 1 — левый клик: назначение макроса заменяет обычный клик. "
    "«Вернуть заводскую функцию» безопасно возвращает 0x81 (левый клик)."
)

_NO_FREE_CELL = (
    "Все 20 ячеек памяти макросов заняты. Верните другую кнопку к заводской функции, "
    "чтобы освободить ячейку, и повторите."
)


def parse_event_lines(text: str) -> list[MacroEvent]:
    """Parse the editor text (one ``MAP:LO:HI`` event per line)."""
    events: list[MacroEvent] = []
    for number, raw_line in enumerate(text.splitlines(), 1):
        line = raw_line.split("#", 1)[0].strip()
        if not line:
            continue
        if ":" not in line and "," not in line:
            line = ":".join(line.split())
        try:
            events.append(MacroEvent.parse(line))
        except ValueError as exc:
            raise ValueError(f"строка {number}: {exc}") from exc
    return events


def events_to_text(events: tuple[MacroEvent, ...]) -> str:
    """Render events as one ``MAP:LO:HI`` line each."""
    return "\n".join(f"{event.map}:{event.data_lo}:{event.data_hi}" for event in events)


def _slot_state(block: MacroBlock) -> str:
    if block.is_unprogrammed:
        return "не запрограммировано"
    if block.is_empty:
        return "пусто"
    return events_label(len(block.events))


def _events_label(count: int) -> str:
    return events_label(count)


def _binding_summary(binding: ButtonBinding, block: MacroBlock | None) -> str:
    """One-line description of what a button currently does."""
    if binding.macro is None:
        return binding_label_ru(binding)
    loops = "" if binding.macro.loops == 1 else f" \u00b7 повтор \u00d7{binding.macro.loops}"
    if block is None or not block.events:
        return "Пустой макрос" + loops
    return f"Макрос \u00b7 {_events_label(len(block.events))}{loops}"


@dataclass(frozen=True, slots=True)
class _Draft:
    """Unsaved edits kept in memory while the user looks at another button."""

    events: tuple[MacroEvent, ...]
    loops: int
    loops_touched: bool


class MacrosPage(QWidget):
    """Button-first macro editor: pick a button, build blocks, save and assign."""

    message = Signal(str, str)

    def __init__(self, service: DeviceService, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.service = service
        self._state: DeviceState | None = None
        self._connected = False
        self._busy = False
        self._loading = False
        self._selected_button = _BUTTON_TOKENS[0]
        self._dirty = False
        self._loops_touched = False
        self._raw_error = ""
        self._loaded_key: tuple[str, int, tuple[MacroEvent, ...]] | None = None
        self._drafts: dict[tuple[int, str], _Draft] = {}
        self._loaded_profile = 0

        outer = QVBoxLayout(self)
        outer.setContentsMargins(28, 24, 28, 24)
        outer.setSpacing(16)

        header = PageHeader(
            "Кнопки и макросы",
            "Выберите кнопку на мыши или в списке, соберите макрос из блоков "
            "и нажмите «Сохранить и назначить».",
        )
        self.backup_button = make_button(
            "Копия карт", variant="ghost", tooltip="Сохранить все карты кнопок и ячейки макросов в JSON-файл"
        )
        self.apply_button = make_button(
            "Применить всё", variant="primary", tooltip="Повторно отправить в мышь карты, подсветку и макросы"
        )
        self.backup_button.clicked.connect(self._backup)
        self.apply_button.clicked.connect(self._apply_all)
        header.add_action(self.backup_button)
        header.add_action(self.apply_button)
        outer.addWidget(header)

        body = QHBoxLayout()
        body.setSpacing(14)

        # -- button list ----------------------------------------------------
        left = QVBoxLayout()
        left.setSpacing(14)
        self.device_view = DeviceView()
        self.device_view.canvas.setMinimumHeight(300)
        self.device_view.buttonActivated.connect(self.select_button)
        left.addWidget(self.device_view)

        buttons_card = Card()
        buttons_layout = QVBoxLayout(buttons_card)
        buttons_layout.setContentsMargins(14, 15, 12, 15)
        buttons_layout.setSpacing(10)

        profile_row = QHBoxLayout()
        profile_row.setContentsMargins(0, 0, 0, 0)
        profile_row.setSpacing(8)
        profile_row.addWidget(make_label("ПРОФИЛЬ", "eyebrow"))
        self.profile_combo = PopupDropdown()
        for profile in range(PROFILE_COUNT):
            self.profile_combo.addItem(f"Профиль {profile + 1}", profile)
        self.profile_combo.currentIndexChanged.connect(self._on_profile_changed)
        profile_row.addWidget(self.profile_combo, 1)
        buttons_layout.addLayout(profile_row)
        buttons_layout.addWidget(
            make_label(
                "Выберите кнопку, чтобы открыть её макрос. Изменения попадают в мышь только после сохранения.",
                "dim",
                wrap=True,
            )
        )

        self.button_table = QTableWidget(len(_BUTTON_TOKENS), 2)
        self.button_table.setHorizontalHeaderLabels(["Кнопка", "Сейчас делает"])
        self.button_table.verticalHeader().setVisible(False)
        self.button_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.button_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.button_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.button_table.setShowGrid(False)
        self.button_table.setAlternatingRowColors(True)
        self.button_table.setProperty("dense", True)
        self.button_table.setMinimumHeight(200)
        self.button_table.setMinimumWidth(300)
        header_view = self.button_table.horizontalHeader()
        header_view.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header_view.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.button_table.currentCellChanged.connect(
            lambda row, _column, _prev_row, _prev_column: self._on_button_row_changed(row)
        )
        buttons_layout.addWidget(self.button_table, 1)
        left.addWidget(buttons_card, 1)
        body.addLayout(left, 5)

        right = QVBoxLayout()
        right.setSpacing(14)

        # -- macro editor ---------------------------------------------------
        editor_card = Card()
        editor_layout = QVBoxLayout(editor_card)
        editor_layout.setContentsMargins(18, 14, 18, 15)
        editor_layout.setSpacing(8)

        title_row = QHBoxLayout()
        title_row.setContentsMargins(0, 0, 0, 0)
        self.button_title = make_label("Основная 1", "h3")
        self.editor_state = StatusTag("Нет устройства")
        title_row.addWidget(self.button_title)
        title_row.addStretch(1)
        title_row.addWidget(self.editor_state)
        editor_layout.addLayout(title_row)

        self.binding_status = make_label("Нет устройства", "muted", wrap=True)
        editor_layout.addWidget(self.binding_status)
        editor_layout.addWidget(Divider())

        add_row = QHBoxLayout()
        add_row.setContentsMargins(0, 0, 0, 0)
        add_row.setSpacing(7)
        add_row.addWidget(make_label("ДОБАВИТЬ БЛОК", "eyebrow"))
        add_row.addSpacing(3)
        self.add_buttons: dict[str, QPushButton] = {}
        for kind, label, tip in (
            ("mouse", "Мышь", "Добавить блок кнопки мыши: клик, удержание или отпускание"),
            ("key", "Клавиша", "Добавить блок обычной клавиши клавиатуры (USB HID usage)"),
            ("move", "Движение", "Добавить блок относительного перемещения курсора"),
            ("delay", "Задержка", "Добавить блок ожидания (Map 6, шаг 10 мс)"),
        ):
            button = make_button(label, tooltip=tip)
            button.setProperty("chip", True)
            button.setIcon(block_badge_icon(kind, 15))
            button.setIconSize(QSize(15, 15))
            button.clicked.connect(lambda _checked=False, k=kind: self._add_block(k))
            self.add_buttons[kind] = button
            add_row.addWidget(button)
        add_row.addStretch(1)
        editor_layout.addLayout(add_row)
        self.add_mouse_button = self.add_buttons["mouse"]
        self.add_key_button = self.add_buttons["key"]
        self.add_move_button = self.add_buttons["move"]
        self.add_delay_button = self.add_buttons["delay"]

        self.block_list = MacroBlockList()
        self.block_list.editRequested.connect(self._edit_block)
        self.block_list.deleteRequested.connect(self._delete_block)
        self.block_list.orderChanged.connect(self._on_order_changed)
        self.block_list.itemSelectionChanged.connect(self._update_block_actions)
        self.block_list.currentRowChanged.connect(lambda _row: self._update_block_actions())
        editor_layout.addWidget(self.block_list)

        hint = make_label(
            "Enter — изменить \u00b7 Del — удалить \u00b7 Ctrl+\u2191/\u2193 — сдвинуть \u00b7 перетаскивание — порядок",
            "dim",
            wrap=True,
        )
        self.block_hint = hint
        editor_layout.addWidget(hint)
        block_actions = QHBoxLayout()
        block_actions.setContentsMargins(0, 0, 0, 0)
        block_actions.setSpacing(4)
        block_actions.addStretch(1)
        self.edit_button = make_button("Изменить", variant="ghost", tooltip="Редактировать выбранный блок")
        self.delete_button = make_button(
            "Удалить", variant="ghost", tooltip="Удалить выбранный блок (клавиша Delete)"
        )
        self.up_button = make_button(
            "Вверх", variant="ghost", tooltip="Сдвинуть выбранный блок вверх (Ctrl+Up)"
        )
        self.down_button = make_button(
            "Вниз", variant="ghost", tooltip="Сдвинуть выбранный блок вниз (Ctrl+Down)"
        )
        for button in (self.edit_button, self.delete_button, self.up_button, self.down_button):
            button.setProperty("chip", True)
        self.edit_button.clicked.connect(lambda: self._edit_block())
        self.delete_button.clicked.connect(lambda: self._delete_block())
        self.up_button.clicked.connect(lambda: self._move_block(-1))
        self.down_button.clicked.connect(lambda: self._move_block(1))
        block_actions.addWidget(self.edit_button)
        block_actions.addWidget(self.delete_button)
        block_actions.addWidget(self.up_button)
        block_actions.addWidget(self.down_button)
        editor_layout.addLayout(block_actions)

        self.raw_error_label = make_label("", "danger", wrap=True)
        self.raw_error_label.hide()
        editor_layout.addWidget(self.raw_error_label)

        self.raw_panel = QWidget()
        raw_layout = QVBoxLayout(self.raw_panel)
        raw_layout.setContentsMargins(0, 0, 0, 0)
        raw_layout.setSpacing(8)
        self.editor = QPlainTextEdit()
        self.editor.setPlaceholderText(_EDITOR_PLACEHOLDER)
        self.editor.setMinimumHeight(128)
        self.editor.setMaximumHeight(236)
        self.editor.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.editor.textChanged.connect(self._on_editor_changed)
        raw_layout.addWidget(self.editor)
        raw_layout.addWidget(make_label(_RAW_HINT, "dim", wrap=True))
        self.raw_panel.hide()
        editor_layout.addWidget(self.raw_panel)

        editor_actions = QHBoxLayout()
        editor_actions.setContentsMargins(0, 0, 0, 0)
        editor_actions.setSpacing(8)
        self.raw_toggle = make_button(
            "Сырые события",
            tooltip="Показать или скрыть текст блоков в виде MAP:LO:HI",
        )
        self.raw_toggle.setCheckable(True)
        self.raw_toggle.setProperty("chip", True)
        self.raw_toggle.toggled.connect(self._on_raw_toggled)
        self.import_button = make_button(
            "Импорт файла",
            variant="ghost",
            tooltip="Загрузить события из макроса производителя .MSMACRO в редактор",
        )
        self.clear_button = make_button(
            "Очистить блоки",
            tooltip="Убрать все блоки из редактора (не сохраняется до «Сохранить и назначить»)",
        )
        self.save_button = make_action(
            "Сохранить и назначить",
            tooltip="Записать макрос в мышь и назначить его выбранной кнопке (Ctrl+S)",
        )
        self.import_button.clicked.connect(self._choose_msmacro)
        self.clear_button.clicked.connect(self._clear_blocks)
        self.save_button.clicked.connect(self._save_macro)
        editor_actions.addWidget(self.raw_toggle)
        editor_actions.addWidget(self.import_button)
        editor_actions.addStretch(1)
        editor_actions.addWidget(self.clear_button)
        editor_layout.addLayout(editor_actions)
        save_row = QHBoxLayout()
        save_row.setContentsMargins(0, 0, 0, 0)
        save_row.addStretch(1)
        save_row.addWidget(self.save_button)
        editor_layout.addLayout(save_row)

        repeat_row = QHBoxLayout()
        repeat_row.setContentsMargins(0, 0, 0, 0)
        repeat_row.setSpacing(8)
        repeat_row.addWidget(make_label("ПОВТОР", "eyebrow"))
        self.loops_spin = QSpinBox()
        self.loops_spin.setRange(1, 255)
        self.loops_spin.setValue(1)
        self.loops_spin.setSuffix("x")
        self.loops_spin.setToolTip("Сколько раз макрос выполняется при каждом нажатии кнопки")
        self.loops_spin.valueChanged.connect(self._on_loops_changed)
        repeat_row.addWidget(self.loops_spin)
        repeat_row.addWidget(
            make_label("Раз за нажатие кнопки.", "dim"),
            1,
        )
        repeat_row.addStretch(1)
        editor_layout.addLayout(repeat_row)

        bind_buttons = QHBoxLayout()
        bind_buttons.setContentsMargins(0, 0, 0, 0)
        bind_buttons.setSpacing(8)
        self.left_warning = make_label(_BUTTON1_WARNING, "dim", wrap=True)
        self.left_warning.hide()
        self.unbind_button = make_button(
            "Вернуть заводскую функцию", tooltip="Убрать макрос с этой кнопки и вернуть действие по умолчанию"
        )
        self.unbind_button.clicked.connect(self._unbind)
        bind_buttons.addWidget(self.left_warning, 1)
        bind_buttons.addStretch(0)
        bind_buttons.addWidget(self.unbind_button)
        editor_layout.addLayout(bind_buttons)

        right.addWidget(editor_card, 0)
        right.addStretch(1)

        body.addLayout(right, 7)
        outer.addLayout(body)
        outer.addStretch(1)

        self._show_empty()

    # -- selection ---------------------------------------------------------
    @property
    def selected_button(self) -> str:
        """Token of the button whose macro is open in the editor."""
        return self._selected_button

    @property
    def selected_slot(self) -> int | None:
        """Hardware cell currently backing the selected button, if it has a macro."""
        binding = self._current_binding()
        return binding.slot if binding is not None else None

    def select_button(self, token: str) -> bool:
        """Select the button *token* (for example ``side:5``) in the button list."""
        try:
            ref = parse_button(token)
        except ValueError:
            return False
        canonical = f"{ref.group}:{ref.number}"
        row = _BUTTON_TOKENS.index(canonical)
        if self.button_table.currentRow() != row:
            self.button_table.setCurrentCell(row, 0)
        if self._selected_button != canonical:
            # The table may be disabled (no device); activate the button directly.
            self._activate_button(canonical)
        return True

    def _on_button_row_changed(self, row: int) -> None:
        if self._loading or not 0 <= row < len(_BUTTON_TOKENS):
            return
        token = _BUTTON_TOKENS[row]
        if token != self._selected_button:
            self._activate_button(token)

    def _stash_draft(self, *, profile: int | None = None) -> None:
        """Remember unsaved edits for the current button before switching away.

        Invalid raw text is deliberately not kept: it cannot be restored safely
        and is discarded on switching, like before drafts existed.
        """
        has_events = self.block_list.count() > 0
        if (
            not self._connected
            or self._raw_error
            or not (self._dirty or (self._loops_touched and has_events))
        ):
            return
        key = (self._loaded_profile if profile is None else profile, self._selected_button)
        self._drafts[key] = _Draft(
            events=tuple(self.block_list.events()),
            loops=int(self.loops_spin.value()),
            loops_touched=self._loops_touched,
        )

    def _activate_button(self, token: str) -> None:
        self.device_view.show_button(token)
        self._stash_draft()
        self._selected_button = token
        self._raw_error = ""
        self._dirty = False
        self._loops_touched = False
        self._load_selected(force=True)
        self._refresh_button_table()

    def _on_profile_changed(self, _index: int = -1) -> None:
        if self._loading:
            return
        self._stash_draft(profile=self._loaded_profile)
        self._loaded_profile = self._selected_profile()
        self._raw_error = ""
        self._dirty = False
        self._loops_touched = False
        self._refresh_button_table()
        self._load_selected(force=True)
        self._refresh_button_table()

    def _current_binding(self) -> ButtonBinding | None:
        if self._state is None:
            return None
        profile = self._selected_profile()
        return self._state.macros.maps[profile].binding_at(self._selected_button)

    def _current_block(self, binding: ButtonBinding | None = None) -> MacroBlock | None:
        binding = binding if binding is not None else self._current_binding()
        if binding is None or binding.slot is None or self._state is None:
            return None
        return self._state.macros.slots[binding.slot - 1]

    # -- state -------------------------------------------------------------
    def _selected_profile(self) -> int:
        data = self.profile_combo.currentData()
        return data if isinstance(data, int) else 0

    def apply_state(self, state: DeviceState) -> None:
        self._connected = True
        self._state = state
        self._loading = True
        try:
            for profile in range(PROFILE_COUNT):
                label = f"Профиль {profile + 1}"
                if profile == state.active_profile:
                    label += " (активен)"
                self.profile_combo.setItemText(profile, label)
            self._refresh_button_table()
            row = _BUTTON_TOKENS.index(self._selected_button)
            if self.button_table.currentRow() != row:
                self.button_table.setCurrentCell(row, 0)
        finally:
            self._loading = False
        binding = self._current_binding()
        if not self._loops_touched:
            was_loading = self._loading
            self._loading = True
            try:
                self.loops_spin.setValue(binding.loops if binding and binding.loops else 1)
            finally:
                self._loading = was_loading
        self._load_selected(force=False)

    def set_connected(self, connected: bool) -> None:
        self._connected = connected
        if not connected:
            self._state = None
            self._dirty = False
            self._loops_touched = False
            self._raw_error = ""
            self._loaded_key = None
            self._drafts.clear()
            self._show_empty()

    def set_busy(self, busy: bool) -> None:
        self._busy = busy
        self._update_enabled()

    # -- helpers -----------------------------------------------------------
    def _show_empty(self) -> None:
        self._loading = True
        try:
            self.button_table.clearContents()
            self.button_table.setRowCount(len(_BUTTON_TOKENS))
            for row, token in enumerate(_BUTTON_TOKENS):
                name_item = QTableWidgetItem(SHORT_BUTTON_LABELS[token])
                name_item.setToolTip(BUTTON_LABELS[token])
                action_item = QTableWidgetItem("\u2014")
                self.button_table.setItem(row, 0, name_item)
                self.button_table.setItem(row, 1, action_item)
        finally:
            self._loading = False
        self._loaded_key = None
        self._set_events([], dirty=False)
        self.button_title.setText(BUTTON_LABELS[self._selected_button])
        self.editor_state.set_state("Нет устройства", "danger")
        self.binding_status.setText("Подключите мышь, чтобы прочитать макросы.")
        self.left_warning.hide()
        self._update_enabled()

    def _refresh_button_table(self) -> None:
        if self._state is None:
            return
        profile = self._selected_profile()
        info = self._state.macros
        button_map = info.maps[profile]
        for row, token in enumerate(_BUTTON_TOKENS):
            ref = parse_button(token)
            binding = button_map.binding_at(ref)
            block = info.slots[binding.slot - 1] if binding.slot is not None else None
            action = _binding_summary(binding, block)
            action_item = self.button_table.item(row, 1)
            if action_item is None:
                action_item = QTableWidgetItem()
                self.button_table.setItem(row, 1, action_item)
            action_item.setText(action)
            font = action_item.font()
            macro = binding.macro
            draft = self._drafts.get((profile, token))
            if draft is not None:
                summary = f"Не сохранено \u00b7 {_events_label(len(draft.events))}"
                if draft.loops != 1:
                    summary += f" \u00b7 повтор \u00d7{draft.loops}"
                action_item.setText(summary)
                action_item.setForeground(QColor(theme.YELLOW))
                font.setBold(True)
                action_item.setToolTip(
                    "Несохранённые правки этой кнопки. Не попадут в мышь, пока вы не нажмёте "
                    "«Сохранить и назначить»."
                )
            elif macro is not None:
                action_item.setForeground(QColor(_MACRO_ACTION_COLOR))
                font.setBold(True)
                action_item.setToolTip(
                    f"Макрос в ячейке {macro.slot} из {MACRO_SLOT_COUNT} — повтор \u00d7{macro.loops}"
                )
            else:
                action_item.setData(Qt.ItemDataRole.ForegroundRole, None)
                font.setBold(False)
                action_item.setToolTip("Заводская функция")
            action_item.setFont(font)
            name_item = self.button_table.item(row, 0)
            if name_item is None:
                name_item = QTableWidgetItem()
                self.button_table.setItem(row, 0, name_item)
            name_item.setText(SHORT_BUTTON_LABELS[token])
            name_item.setToolTip(BUTTON_LABELS[token])

    def _set_events(
        self,
        events: list[MacroEvent],
        *,
        dirty: bool,
        select_row: int | None = None,
        flash: bool = False,
    ) -> None:
        """Replace the block list and raw text with *events* in one step."""
        was_loading = self._loading
        self._loading = True
        try:
            self.editor.setPlainText(events_to_text(tuple(events)))
        finally:
            self._loading = was_loading
        self.block_list.set_events(events)
        if select_row is not None and events:
            self.block_list.select_row(select_row, flash=flash)
        self._dirty = dirty
        self._raw_error = ""
        self._update_raw_error()
        self._update_header()
        self._update_block_actions()
        self._update_enabled()

    def _load_selected(self, *, force: bool) -> None:
        binding = self._current_binding()
        block = self._current_block(binding)
        events = list(block.events) if block is not None and not block.is_unprogrammed else []
        profile = self._selected_profile()
        self._loaded_profile = profile
        key = (self._selected_button, profile, tuple(events))
        if not force and (self._dirty or key == self._loaded_key):
            self._update_header()
            self._update_binding_status()
            self._update_enabled()
            return
        draft = self._drafts.get((profile, self._selected_button))
        if draft is not None:
            self._loaded_key = key
            self._raw_error = ""
            self._loops_touched = draft.loops_touched
            was_loading = self._loading
            self._loading = True
            try:
                self.loops_spin.setValue(max(1, min(255, draft.loops)))
            finally:
                self._loading = was_loading
            self._set_events(list(draft.events), dirty=True)
            self._update_header()
            self._update_binding_status()
            self._update_enabled()
            return
        self._loaded_key = key
        self._dirty = False
        self._raw_error = ""
        self._loops_touched = False
        was_loading = self._loading
        self._loading = True
        try:
            self.loops_spin.setValue(binding.loops if binding is not None and binding.loops else 1)
        finally:
            self._loading = was_loading
        self._set_events(events, dirty=False)
        self._update_header()
        self._update_binding_status()
        self._update_enabled()

    def _update_header(self) -> None:
        binding = self._current_binding()
        block = self._current_block(binding)
        count = self.block_list.count()
        self.button_title.setText(BUTTON_LABELS[self._selected_button])
        if self._state is None:
            self.editor_state.set_state("Нет устройства", "danger")
        elif self._raw_error:
            self.editor_state.set_state("Неверный сырой текст", "danger")
        elif binding is not None and binding.macro is not None:
            if self._dirty or self._loops_touched:
                self.editor_state.set_state(f"Не сохранено \u00b7 {_events_label(count)}", "warning")
            elif block is None or block.is_empty or block.is_unprogrammed:
                self.editor_state.set_state("Пустой макрос", "neutral")
            else:
                self.editor_state.set_state(_slot_state(block), "success")
        elif self._dirty or count:
            self.editor_state.set_state(f"Новый \u00b7 {_events_label(count)}", "accent")
        else:
            self.editor_state.set_state("Макроса пока нет", "neutral")

    def _update_raw_error(self) -> None:
        if self._raw_error:
            self.raw_error_label.setText(self._raw_error)
            self.raw_error_label.show()
        else:
            self.raw_error_label.hide()

    def _update_binding_status(self) -> None:
        if self._state is None:
            self.binding_status.setText("Подключите мышь, чтобы прочитать макросы.")
            self.left_warning.hide()
            return
        profile = self._selected_profile()
        ref = parse_button(self._selected_button)
        binding = self._state.macros.maps[profile].binding_at(ref)
        block = self._current_block(binding)
        summary = _binding_summary(binding, block)
        text = f"Профиль {profile + 1} \u00b7 {button_name_ru(ref)}: {summary}"
        if binding.macro is not None:
            text += f" \u00b7 ячейка {binding.macro.slot} из {MACRO_SLOT_COUNT}"
        self.binding_status.setText(text)
        self.left_warning.setVisible(ref.id == 1)

    def _on_editor_changed(self) -> None:
        if self._loading:
            return
        try:
            events = parse_event_lines(self.editor.toPlainText())
        except ValueError as exc:
            self._raw_error = f"Ошибка сырых событий: {exc}"
            self._dirty = True
            self._update_raw_error()
            self._update_header()
            self._update_enabled()
            return
        self._raw_error = ""
        self._update_raw_error()
        row = self.block_list.current_row()
        self.block_list.set_events(events)
        if events and row >= 0:
            self.block_list.select_row(min(row, len(events) - 1))
        self._dirty = True
        self._update_header()
        self._update_block_actions()
        self._update_enabled()

    def _on_loops_changed(self, _value: int) -> None:
        if self._loading:
            return
        self._loops_touched = True
        self._update_header()
        self._update_enabled()

    def _sync_editor_from_blocks(self) -> None:
        events = self.block_list.events()
        was_loading = self._loading
        self._loading = True
        try:
            self.editor.setPlainText(events_to_text(tuple(events)))
        finally:
            self._loading = was_loading
        self._raw_error = ""
        self._update_raw_error()
        self._dirty = True
        self._update_header()
        self._update_block_actions()
        self._update_enabled()

    def _on_raw_toggled(self, checked: bool) -> None:
        self.raw_panel.setVisible(bool(checked))

    def _update_block_actions(self) -> None:
        editable = self._connected and not self._busy
        row = self.block_list.current_row()
        count = self.block_list.count()
        selected = row >= 0 and row < count
        self.edit_button.setEnabled(editable and selected)
        self.delete_button.setEnabled(editable and selected)
        self.up_button.setEnabled(editable and selected and row > 0)
        self.down_button.setEnabled(editable and selected and row < count - 1)

    def _update_enabled(self) -> None:
        editable = self._connected and not self._busy
        has_device = self._connected
        binding = self._current_binding()
        has_events = self.block_list.count() > 0
        loops_changed = (
            binding is not None
            and binding.macro is not None
            and int(self.loops_spin.value()) != binding.macro.loops
        )
        is_macro = binding is not None and binding.macro is not None
        can_save = editable and (
            (has_events and (self._dirty or not is_macro or loops_changed)) or bool(self._raw_error)
        )
        self.button_table.setEnabled(has_device)
        self.block_list.setEnabled(editable)
        for button in self.add_buttons.values():
            button.setEnabled(editable)
        self.raw_toggle.setEnabled(editable)
        self.editor.setEnabled(editable)
        self.import_button.setEnabled(editable)
        self.clear_button.setEnabled(editable and has_events)
        self.save_button.setEnabled(can_save)
        self.profile_combo.setEnabled(editable)
        self.loops_spin.setEnabled(editable)
        self.unbind_button.setEnabled(editable and binding is not None and not binding.is_default)
        self.apply_button.setEnabled(editable)
        self.backup_button.setEnabled(editable)
        self._update_block_actions()

    # -- block editing -----------------------------------------------------
    def _exec_block_dialog(self, dialog: BlockDialog) -> bool:
        """Run a block dialog modally (tests monkeypatch this hook)."""
        return dialog.exec() == QDialog.DialogCode.Accepted

    def _add_block(self, kind: str) -> None:
        if not self._connected or self._busy:
            return
        dialog = BlockDialog(kind, None, self)
        if not self._exec_block_dialog(dialog):
            return
        events = self.block_list.events()
        row = self.block_list.current_row()
        insert_at = len(events) if row < 0 else row + 1
        added = dialog.events()
        updated = events[:insert_at] + added + events[insert_at:]
        self._set_events(updated, dirty=True, select_row=insert_at + len(added) - 1, flash=True)

    def _edit_block(self, row: int | None = None) -> None:
        if not self._connected or self._busy:
            return
        if row is None:
            row = self.block_list.current_row()
        events = self.block_list.events()
        if row is None or not 0 <= row < len(events):
            return
        event = events[row]
        info = classify_event(event)
        dialog = BlockDialog(info.edit_kind, event, self)
        if not self._exec_block_dialog(dialog):
            return
        replacement = dialog.events()
        updated = events[:row] + replacement + events[row + 1 :]
        self._set_events(updated, dirty=True, select_row=row + len(replacement) - 1, flash=True)

    def _delete_block(self, row: int | None = None) -> None:
        if not self._connected or self._busy:
            return
        if row is None:
            row = self.block_list.current_row()
        events = self.block_list.events()
        if row is None or not 0 <= row < len(events):
            return
        updated = events[:row] + events[row + 1 :]
        select = min(row, len(updated) - 1) if updated else None
        self._set_events(updated, dirty=True, select_row=select)

    def _move_block(self, delta: int) -> None:
        if not self._connected or self._busy:
            return
        row = self.block_list.current_row()
        events = self.block_list.events()
        target = row + delta
        if row < 0 or not 0 <= target < len(events):
            return
        updated = list(events)
        updated[row], updated[target] = updated[target], updated[row]
        self._set_events(updated, dirty=True, select_row=target, flash=True)

    def _on_order_changed(self) -> None:
        if self._loading:
            return
        self._sync_editor_from_blocks()

    # -- actions -----------------------------------------------------------
    def _parse_editor(self) -> list[MacroEvent] | None:
        try:
            return parse_event_lines(self.editor.toPlainText())
        except ValueError as exc:
            self.message.emit("error", f"Недопустимые события макроса: {exc}")
            return None

    def _allocate_slot(self) -> int | None:
        """First hardware cell that is neither bound to a button nor holds data."""
        if self._state is None:
            return None
        info = self._state.macros
        used = set(info.slot_usage())
        for slot in range(1, MACRO_SLOT_COUNT + 1):
            if slot in used:
                continue
            block = info.slots[slot - 1]
            if block.is_unprogrammed or block.is_empty:
                return slot
        return None

    def save_macro(self) -> None:
        """Store the editor blocks in the mouse and assign them to the selected button."""
        if not self._connected or self._busy:
            return
        events = self._parse_editor()
        if events is None:
            return
        if not events:
            self.message.emit("warning", "Добавьте хотя бы один блок, прежде чем назначать макрос.")
            return
        profile = self._selected_profile()
        ref = parse_button(self._selected_button)
        binding = self._current_binding()
        slot = binding.slot if binding is not None and binding.slot is not None else None
        if slot is None:
            slot = self._allocate_slot()
        if slot is None:
            self.message.emit("error", _NO_FREE_CELL)
            return
        loops = int(self.loops_spin.value())

        def work(mouse: Mouse) -> DeviceState:
            mouse.macros.set_slot(slot, events)
            mouse.macros.bind(ref, slot, loops, profile=profile)
            return read_state(mouse)

        def done(result: object) -> None:
            self._dirty = False
            self._loops_touched = False
            self._loaded_key = None
            self._drafts.pop((profile, f"{ref.group}:{ref.number}"), None)
            text = (
                f"Профиль {profile + 1} \u00b7 {button_name_ru(ref)}: макрос сохранён и назначен "
                f"({_events_label(len(events))}, повтор \u00d7{loops})."
            )
            self._on_macro_written(result, text, flash=True)
            self._refresh_button_table()

        self.service.run(work, done, label=f"Сохранение макроса для {button_name_ru(ref)}…")

    def _save_macro(self) -> None:
        self.save_macro()

    def clear_blocks(self) -> None:
        """Empty the editor for the selected button (not written until Save & assign)."""
        if not self._connected or self._busy:
            return
        self._set_events([], dirty=True)

    def _clear_blocks(self) -> None:
        self.clear_blocks()

    def import_msmacro(self, path: Path | str) -> None:
        """Load a vendor ``.MSMACRO`` file into the editor (does not write to the mouse)."""
        try:
            events = load_msmacro(path)
        except OSError as exc:
            self.message.emit("error", f"Не удалось прочитать {path}: {exc}")
            return
        self._set_events(list(events), dirty=True, select_row=0 if events else None, flash=False)
        self.message.emit(
            "info",
            f"Загружено событий: {len(events)} из {Path(path).name}. "
            "Проверьте их и нажмите «Сохранить и назначить».",
        )

    def _choose_msmacro(self) -> None:
        path, _selected = QFileDialog.getOpenFileName(
            self,
            "Импорт макроса производителя",
            "",
            "Макросы производителя (*.MSMACRO *.msmacro *.txt);;Все файлы (*)",
        )
        if path:
            self.import_msmacro(path)

    def unbind(self) -> None:
        """Restore the factory function of the selected button (applies immediately)."""
        if not self._connected or self._busy:
            return
        profile = self._selected_profile()
        ref = parse_button(self._selected_button)
        binding = self._current_binding()
        slot = binding.slot if binding is not None else None
        clear_slot = False
        if slot is not None and self._state is not None:
            others = [
                use for use in self._state.macros.slot_usage().get(slot, ()) if use != (profile, ref.id)
            ]
            clear_slot = not others

        def work(mouse: Mouse) -> DeviceState:
            mouse.macros.unbind(ref, profile=profile)
            if clear_slot and slot is not None:
                mouse.macros.clear_slot(slot)
            return read_state(mouse)

        def done(result: object) -> None:
            self._dirty = False
            self._loops_touched = False
            self._loaded_key = None
            self._drafts.pop((profile, f"{ref.group}:{ref.number}"), None)
            self._on_result(
                result,
                f"Профиль {profile + 1} \u00b7 {button_name_ru(ref)}: возвращена заводская функция.",
            )
            self._refresh_button_table()

        self.service.run(work, done, label=f"Возврат {button_name_ru(ref)}…")

    def _unbind(self) -> None:
        self.unbind()

    def apply_all(self) -> None:
        """Re-send the full vendor Apply sequence."""
        if not self._connected or self._busy:
            return

        def work(mouse: Mouse) -> DeviceState:
            mouse.macros.apply()
            return read_state(mouse)

        self.service.run(
            work,
            lambda result: self._on_result(result, "Все карты, подсветка и макросы применены и проверены."),
            label="Применение карт и макросов…",
        )

    def _apply_all(self) -> None:
        self.apply_all()

    def backup(self) -> None:
        """Save every button map and macro cell to a JSON backup."""
        if not self._connected or self._busy:
            return

        def work(mouse: Mouse) -> str:
            return str(mouse.macros.backup())

        self.service.run(
            work,
            lambda result: self.message.emit("success", f"Карты кнопок и макросы сохранены в {result}"),
            label="Сохранение резервной копии макросов…",
        )

    def _backup(self) -> None:
        self.backup()

    def _on_macro_written(self, result: object, text: str, *, flash: bool = False) -> None:
        self._dirty = False
        if isinstance(result, DeviceState):
            self.service.publish(result)
        if flash:
            self.save_button.flash_success("Сохранено")
        self.message.emit("success", text)

    def _on_result(self, result: object, text: str) -> None:
        if isinstance(result, DeviceState):
            self.service.publish(result)
        self.message.emit("success", text)
