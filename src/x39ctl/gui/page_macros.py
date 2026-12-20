"""Macros page: the twenty hardware macro slots and button bindings."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QPlainTextEdit,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..device import Mouse
from ..macro import (
    MACRO_SLOT_COUNT,
    MacroBlock,
    MacroEvent,
    load_msmacro,
    macro_slot_address,
    parse_button,
)
from ..protocol import PROFILE_COUNT
from .service import DeviceService, DeviceState, read_state
from .widgets import Card, Divider, PageHeader, make_action, make_button, make_label

#: Labels for every physical button entry (key = button token passed to the API).
BUTTON_LABELS: dict[str, str] = {
    "main:1": "Main 1 · left click",
    "main:2": "Main 2 · right click",
    "main:3": "Main 3 · middle click",
    "main:4": "Main 4 · DPI function",
    "main:5": "Main 5 · factory function 8A",
    "main:6": "Main 6 · factory function 89",
    "side:1": "Side 1 · key 1",
    "side:2": "Side 2 · key 2",
    "side:3": "Side 3 · key 3",
    "side:4": "Side 4 · key 4",
    "side:5": "Side 5 · key 5 (numeric side button)",
    "side:6": "Side 6 · key 6",
    "side:7": "Side 7 · key 7",
    "side:8": "Side 8 · key 8",
    "side:9": "Side 9 · key 9",
    "side:10": "Side 10 · key 0",
    "side:11": "Side 11 · keypad +",
    "side:12": "Side 12 · keypad -",
    "extra:1": "Extra 1 · factory function 8B",
    "extra:2": "Extra 2 · factory function 8C",
}

_EDITOR_PLACEHOLDER = (
    "One raw event per line, for example:\n"
    "129:1:0  left button down\n"
    "1:1:0    left button up\n"
    "132:27:0 keyboard key down (usage 0x1b = X)\n"
    "4:27:0   keyboard key up\n"
    "6:25:0   250 ms delay (Map 6 = 10 * (HI:LO) ms)"
)

_BUTTON1_WARNING = (
    "Main 1 is left click: binding a macro replaces normal clicking. "
    "Restore factory function puts 0x81 (left click) back safely."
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
            raise ValueError(f"line {number}: {exc}") from exc
    return events


def events_to_text(events: tuple[MacroEvent, ...]) -> str:
    """Render events as one ``MAP:LO:HI`` line each."""
    return "\n".join(f"{event.map}:{event.data_lo}:{event.data_hi}" for event in events)


def _slot_state(block: MacroBlock) -> str:
    if block.is_unprogrammed:
        return "unprogrammed"
    if block.is_empty:
        return "empty"
    count = len(block.events)
    return f"{count} event" + ("" if count == 1 else "s")


class MacrosPage(QWidget):
    """Editor for the hardware macro slots and per-profile button bindings."""

    message = Signal(str, str)

    def __init__(self, service: DeviceService, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.service = service
        self._state: DeviceState | None = None
        self._connected = False
        self._busy = False
        self._loading = False
        self._selected_slot = 1
        self._dirty = False

        outer = QVBoxLayout(self)
        outer.setContentsMargins(28, 24, 28, 24)
        outer.setSpacing(16)

        header = PageHeader(
            "Macros & buttons",
            "Twenty hardware macro slots store raw 3-byte events; any physical button can run a "
            "slot. Writes use the vendor Apply sequence and are verified by reading them back.",
        )
        self.backup_button = make_button(
            "Backup maps", variant="ghost", tooltip="Save all button maps and macro slots to a JSON file"
        )
        self.apply_button = make_button(
            "Apply all", variant="primary", tooltip="Re-send maps, lighting and macros to the mouse"
        )
        self.backup_button.clicked.connect(self._backup)
        self.apply_button.clicked.connect(self._apply_all)
        header.add_action(self.backup_button)
        header.add_action(self.apply_button)
        outer.addWidget(header)

        body = QHBoxLayout()
        body.setSpacing(14)

        # -- macro slot list ------------------------------------------------
        slots_card = Card()
        slots_layout = QVBoxLayout(slots_card)
        slots_layout.setContentsMargins(18, 15, 18, 17)
        slots_layout.setSpacing(10)
        slots_layout.addWidget(make_label("Macro slots", "h3"))
        slots_layout.addWidget(
            make_label(
                "Pick a slot to edit it. “Used by” shows which profile and button run it.",
                "dim",
                wrap=True,
            )
        )
        self.slot_table = QTableWidget(MACRO_SLOT_COUNT, 4)
        self.slot_table.setHorizontalHeaderLabels(["Slot", "Events", "Used by", "Summary"])
        self.slot_table.verticalHeader().setVisible(False)
        self.slot_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.slot_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.slot_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.slot_table.setShowGrid(False)
        self.slot_table.setAlternatingRowColors(True)
        self.slot_table.setMinimumHeight(430)
        header_view = self.slot_table.horizontalHeader()
        header_view.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header_view.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header_view.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        header_view.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.slot_table.currentCellChanged.connect(
            lambda row, _column, _prev_row, _prev_column: self._select_slot(row)
        )
        slots_layout.addWidget(self.slot_table, 1)
        body.addWidget(slots_card, 3)

        right = QVBoxLayout()
        right.setSpacing(14)

        # -- slot editor ----------------------------------------------------
        editor_card = Card()
        editor_layout = QVBoxLayout(editor_card)
        editor_layout.setContentsMargins(18, 15, 18, 17)
        editor_layout.setSpacing(10)

        title_row = QHBoxLayout()
        title_row.setContentsMargins(0, 0, 0, 0)
        self.slot_title = make_label("Slot 1", "h3")
        self.slot_state = make_label("No device", "chip")
        title_row.addWidget(self.slot_title)
        title_row.addStretch(1)
        title_row.addWidget(self.slot_state)
        editor_layout.addLayout(title_row)
        editor_layout.addWidget(Divider())

        self.editor = QPlainTextEdit()
        self.editor.setPlaceholderText(_EDITOR_PLACEHOLDER)
        self.editor.setMinimumHeight(170)
        self.editor.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.editor.textChanged.connect(self._on_editor_changed)
        editor_layout.addWidget(self.editor, 1)

        editor_layout.addWidget(
            make_label(
                "Each line is one raw 3-byte event MAP:LO:HI (decimal or 0x hex). "
                "Map 6 is a delay: 10 * (HI:LO) ms, so 6:1:0 waits 10 ms. Without any "
                "delay the vendor tool inserts a 10 ms delay after every four events.",
                "dim",
                wrap=True,
            )
        )

        editor_actions = QHBoxLayout()
        editor_actions.setContentsMargins(0, 0, 0, 0)
        editor_actions.setSpacing(8)
        self.import_button = make_button(
            "Import .MSMACRO...", variant="ghost", tooltip="Load events from a vendor macro file"
        )
        self.clear_button = make_button("Clear slot", tooltip="Replace the slot with an empty macro")
        self.save_button = make_action(
            "Save macro", tooltip="Write the events to the selected slot and verify"
        )
        self.import_button.clicked.connect(self._choose_msmacro)
        self.clear_button.clicked.connect(self._clear_macro)
        self.save_button.clicked.connect(self._save_macro)
        editor_actions.addWidget(self.import_button)
        editor_actions.addStretch(1)
        editor_actions.addWidget(self.clear_button)
        editor_actions.addWidget(self.save_button)
        editor_layout.addLayout(editor_actions)
        right.addWidget(editor_card, 1)

        # -- button binding --------------------------------------------------
        bind_card = Card()
        bind_layout = QVBoxLayout(bind_card)
        bind_layout.setContentsMargins(18, 15, 18, 17)
        bind_layout.setSpacing(10)
        bind_layout.addWidget(make_label("Button binding", "h3"))

        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(8)

        grid.addWidget(make_label("PROFILE", "eyebrow"), 0, 0)
        self.profile_combo = QComboBox()
        for profile in range(PROFILE_COUNT):
            self.profile_combo.addItem(f"Profile {profile + 1}", profile)
        self.profile_combo.currentIndexChanged.connect(self._on_binding_choice)
        grid.addWidget(self.profile_combo, 0, 1)

        grid.addWidget(make_label("BUTTON", "eyebrow"), 0, 2)
        self.button_combo = QComboBox()
        for token, label in BUTTON_LABELS.items():
            self.button_combo.addItem(label, token)
        self.button_combo.currentIndexChanged.connect(self._on_binding_choice)
        grid.addWidget(self.button_combo, 0, 3)

        grid.addWidget(make_label("REPEAT", "eyebrow"), 1, 0)
        self.loops_spin = QSpinBox()
        self.loops_spin.setRange(1, 255)
        self.loops_spin.setValue(1)
        self.loops_spin.setSuffix("x")
        self.loops_spin.setToolTip("How many times the macro runs each time the button is pressed")
        grid.addWidget(self.loops_spin, 1, 1)

        self.bind_button = make_button(
            "Bind to selected slot",
            variant="primary",
            tooltip="Bind this button to the macro slot on the left",
        )
        self.unbind_button = make_button(
            "Restore factory function", tooltip="Restore the default action of this button"
        )
        self.bind_button.clicked.connect(self._bind)
        self.unbind_button.clicked.connect(self._unbind)
        grid.addWidget(self.bind_button, 1, 2)
        grid.addWidget(self.unbind_button, 1, 3)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(3, 1)
        bind_layout.addLayout(grid)

        self.binding_status = make_label("No device", "muted")
        bind_layout.addWidget(self.binding_status)
        self.left_warning = make_label(_BUTTON1_WARNING, "dim", wrap=True)
        self.left_warning.hide()
        bind_layout.addWidget(self.left_warning)
        right.addWidget(bind_card)
        right.addStretch(1)

        body.addLayout(right, 4)
        outer.addLayout(body)
        outer.addStretch(1)

        self._show_empty()

    def select_button(self, token: str) -> bool:
        """Select the binding editor entry for *token* (for example ``side:5``)."""
        index = self.button_combo.findData(token)
        if index < 0:
            return False
        self.button_combo.setCurrentIndex(index)
        return True

    # -- state -------------------------------------------------------------
    def apply_state(self, state: DeviceState) -> None:
        self._connected = True
        self._state = state
        info = state.macros
        usage = info.slot_usage()
        self._loading = True
        try:
            for index in range(MACRO_SLOT_COUNT):
                slot = index + 1
                block = info.slots[index]
                used = (
                    ", ".join(
                        f"p{profile + 1}:{parse_button(button).short}"
                        for profile, button in usage.get(slot, ())
                    )
                    or "—"
                )
                if block.is_unprogrammed:
                    summary = "(unprogrammed)"
                elif block.is_empty:
                    summary = "(empty)"
                else:
                    summary = ", ".join(event.describe() for event in block.events[:2])
                    if len(block.events) > 2:
                        summary += f" … +{len(block.events) - 2}"
                values = (str(slot), str(len(block.events)), used, summary)
                for column, value in enumerate(values):
                    item = QTableWidgetItem(value)
                    if column in (0, 1):
                        item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                    item.setToolTip(value)
                    self.slot_table.setItem(index, column, item)

            current = self.profile_combo.currentData()
            for profile in range(PROFILE_COUNT):
                label = f"Profile {profile + 1}"
                if profile == state.active_profile:
                    label += " (active)"
                self.profile_combo.setItemText(profile, label)
            if current is not None:
                self.profile_combo.setCurrentIndex(int(current))
            self.slot_table.setCurrentCell(self._selected_slot - 1, 0)
            self._refresh_editor(force=False)
        finally:
            self._loading = False
        self._update_binding_status()
        self._update_enabled()

    def set_connected(self, connected: bool) -> None:
        self._connected = connected
        if not connected:
            self._state = None
            self._dirty = False
            self._show_empty()

    def set_busy(self, busy: bool) -> None:
        self._busy = busy
        self._update_enabled()

    # -- helpers -----------------------------------------------------------
    def _show_empty(self) -> None:
        self._loading = True
        try:
            self.slot_table.clearContents()
            self.slot_table.setRowCount(0)
            self.slot_table.setRowCount(MACRO_SLOT_COUNT)
            for index in range(MACRO_SLOT_COUNT):
                for column in range(4):
                    item = QTableWidgetItem("—" if column != 0 else str(index + 1))
                    if column in (0, 1):
                        item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                    self.slot_table.setItem(index, column, item)
            self.editor.clear()
        finally:
            self._loading = False
        self.slot_title.setText(f"Slot {self._selected_slot}")
        self.slot_state.setText("No device")
        self.binding_status.setText("Connect the mouse to read its macros.")
        self.left_warning.hide()
        self._update_enabled()

    def _slot_block(self) -> MacroBlock | None:
        if self._state is None:
            return None
        return self._state.macros.slots[self._selected_slot - 1]

    def _refresh_editor(self, *, force: bool) -> None:
        block = self._slot_block()
        if block is None:
            return
        if self._dirty and not force:
            self._update_slot_header(block)
            return
        self._loading = True
        try:
            self.editor.setPlainText(events_to_text(block.events))
            self._dirty = False
        finally:
            self._loading = False
        self._update_slot_header(block)

    def _update_slot_header(self, block: MacroBlock | None = None) -> None:
        block = block or self._slot_block()
        address = macro_slot_address(self._selected_slot)
        self.slot_title.setText(f"Slot {self._selected_slot} · 0x{address:04X}")
        self.slot_state.setText(_slot_state(block) if block is not None else "No device")

    def _select_slot(self, row: int) -> None:
        if self._loading or row < 0 or row >= MACRO_SLOT_COUNT:
            return
        self._selected_slot = row + 1
        self._dirty = False
        self._refresh_editor(force=True)
        self._update_enabled()

    def _on_editor_changed(self) -> None:
        if self._loading:
            return
        self._dirty = True
        self._update_enabled()

    def _on_binding_choice(self, _index: int = -1) -> None:
        if self._loading:
            return
        self._update_binding_status()

    def _update_binding_status(self) -> None:
        if self._state is None:
            self.binding_status.setText("Connect the mouse to read its macros.")
            self.left_warning.hide()
            return
        profile = int(self.profile_combo.currentData())
        ref = parse_button(str(self.button_combo.currentData()))
        binding = self._state.macros.maps[profile].binding_at(ref)
        self.binding_status.setText(f"Profile {profile + 1} · {ref.name}: {binding.label}")
        self.left_warning.setVisible(ref.id == 1)

    def _update_enabled(self) -> None:
        editable = self._connected and not self._busy
        has_device = self._connected
        self.slot_table.setEnabled(has_device)
        self.editor.setEnabled(editable)
        self.import_button.setEnabled(editable)
        self.clear_button.setEnabled(editable)
        self.save_button.setEnabled(editable and self._dirty)
        self.profile_combo.setEnabled(editable)
        self.button_combo.setEnabled(editable)
        self.loops_spin.setEnabled(editable)
        self.bind_button.setEnabled(editable)
        self.unbind_button.setEnabled(editable)
        self.apply_button.setEnabled(editable)
        self.backup_button.setEnabled(editable)

    # -- actions -----------------------------------------------------------
    def _parse_editor(self) -> list[MacroEvent] | None:
        try:
            return parse_event_lines(self.editor.toPlainText())
        except ValueError as exc:
            self.message.emit("error", f"Invalid macro events: {exc}")
            return None

    def save_macro(self) -> None:
        """Write the editor contents to the selected macro slot."""
        if not self._connected or self._busy:
            return
        events = self._parse_editor()
        if events is None:
            return
        slot = self._selected_slot

        def work(mouse: Mouse) -> DeviceState:
            mouse.macros.set_slot(slot, events)
            return read_state(mouse)

        self.service.run(
            work,
            lambda result: self._on_macro_written(
                result, f"Macro slot {slot} was written and verified.", flash=True
            ),
            label=f"Writing macro slot {slot}...",
        )

    def _save_macro(self) -> None:
        self.save_macro()

    def clear_macro(self) -> None:
        """Replace the selected macro slot with an empty macro."""
        if not self._connected or self._busy:
            return
        slot = self._selected_slot

        def work(mouse: Mouse) -> DeviceState:
            mouse.macros.clear_slot(slot)
            return read_state(mouse)

        self.service.run(
            work,
            lambda result: self._on_macro_written(result, f"Macro slot {slot} was cleared."),
            label=f"Clearing macro slot {slot}...",
        )

    def _clear_macro(self) -> None:
        self.clear_macro()

    def import_msmacro(self, path: Path | str) -> None:
        """Load a vendor ``.MSMACRO`` file into the editor (does not write to the mouse)."""
        try:
            events = load_msmacro(path)
        except OSError as exc:
            self.message.emit("error", f"Cannot read {path}: {exc}")
            return
        self._loading = True
        try:
            self.editor.setPlainText(events_to_text(tuple(events)))
            self._dirty = True
        finally:
            self._loading = False
        self._update_enabled()
        self.message.emit(
            "info",
            f"Loaded {len(events)} event(s) from {Path(path).name}. Review them, then press Save macro.",
        )

    def _choose_msmacro(self) -> None:
        path, _selected = QFileDialog.getOpenFileName(
            self,
            "Import vendor macro",
            "",
            "Vendor macros (*.MSMACRO *.msmacro *.txt);;All files (*)",
        )
        if path:
            self.import_msmacro(path)

    def bind(self) -> None:
        """Bind the chosen button to the selected macro slot (applies immediately)."""
        if not self._connected or self._busy:
            return
        slot = self._selected_slot
        ref = parse_button(str(self.button_combo.currentData()))
        loops = int(self.loops_spin.value())
        profile = int(self.profile_combo.currentData())

        def work(mouse: Mouse) -> DeviceState:
            mouse.macros.bind(ref, slot, loops, profile=profile)
            return read_state(mouse)

        self.service.run(
            work,
            lambda result: self._on_result(
                result, f"Profile {profile + 1} {ref.name} is now bound to macro slot {slot}."
            ),
            label=f"Binding {ref.name}...",
        )

    def _bind(self) -> None:
        self.bind()

    def unbind(self) -> None:
        """Restore the factory function of the chosen button (applies immediately)."""
        if not self._connected or self._busy:
            return
        ref = parse_button(str(self.button_combo.currentData()))
        profile = int(self.profile_combo.currentData())

        def work(mouse: Mouse) -> DeviceState:
            mouse.macros.unbind(ref, profile=profile)
            return read_state(mouse)

        self.service.run(
            work,
            lambda result: self._on_result(
                result, f"Profile {profile + 1} {ref.name} was restored to its factory function."
            ),
            label=f"Restoring {ref.name}...",
        )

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
            lambda result: self._on_result(
                result, "All maps, lighting and macros were applied and verified."
            ),
            label="Applying maps and macros...",
        )

    def _apply_all(self) -> None:
        self.apply_all()

    def backup(self) -> None:
        """Save every button map and macro slot to a JSON backup."""
        if not self._connected or self._busy:
            return

        def work(mouse: Mouse) -> str:
            return str(mouse.macros.backup())

        self.service.run(
            work,
            lambda result: self.message.emit("success", f"Saved button maps and macros to {result}"),
            label="Saving macro backup...",
        )

    def _backup(self) -> None:
        self.backup()

    def _on_macro_written(self, result: object, text: str, *, flash: bool = False) -> None:
        self._dirty = False
        if isinstance(result, DeviceState):
            self.service.publish(result)
        if flash:
            self.save_button.flash_success()
        self.message.emit("success", text)

    def _on_result(self, result: object, text: str) -> None:
        if isinstance(result, DeviceState):
            self.service.publish(result)
        self.message.emit("success", text)
