"""DPI stages page: read, edit and activate the five sensitivity stages."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QButtonGroup, QHBoxLayout, QVBoxLayout, QWidget

from ..device import Mouse
from ..dpi import DpiInfo
from .dpi_widgets import DpiStageRow
from .painters import DpiBars
from .service import DeviceService, DeviceState, read_state
from .widgets import Card, Divider, PageHeader, make_action, make_label


class DpiPage(QWidget):
    """Editor for the five DPI stages of the active profile."""

    message = Signal(str, str)

    def __init__(self, service: DeviceService, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.service = service
        self._connected = False
        self._busy = False
        self._profile: int | None = None
        self._loaded: dict[int, tuple[int, int, bool]] = {}
        self._loaded_active: int | None = None
        self._rows: list[DpiStageRow] = []

        outer = QVBoxLayout(self)
        outer.setContentsMargins(28, 24, 28, 24)
        outer.setSpacing(16)

        header = PageHeader(
            "DPI stages",
            "Five onboard sensitivity presets. Select the radio button to choose which one is active.",
        )
        self.apply_button = make_action(
            "Apply changes", tooltip="Write changed stages and verify them"
        )
        self.apply_button.clicked.connect(self._apply)
        header.add_action(self.apply_button)
        outer.addWidget(header)

        note = Card(soft=True)
        note_layout = QHBoxLayout(note)
        note_layout.setContentsMargins(16, 11, 16, 11)
        note_layout.setSpacing(10)
        dot = make_label("i", "accent")
        dot.setStyleSheet("font-weight: 800;")
        note_layout.addWidget(dot, 0, Qt.AlignmentFlag.AlignTop)
        note_layout.addWidget(
            make_label(
                "Stages are numbered 1-5. The firmware stores the selected stage as an index 0-4; "
                "x39ctl converts it automatically and never writes the out-of-range value 5.",
                "muted",
                wrap=True,
            ),
            1,
        )
        outer.addWidget(note)

        body = QHBoxLayout()
        body.setSpacing(14)

        card = Card()
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(18, 16, 18, 16)
        card_layout.setSpacing(9)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 4)
        top.addWidget(make_label("Sensitivity stages", "h3"))
        top.addStretch(1)
        self.profile_label = make_label("Waiting for device", "dim")
        top.addWidget(self.profile_label)
        card_layout.addLayout(top)

        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        for stage in range(1, 6):
            row = DpiStageRow(stage)
            row.changed.connect(self._on_changed)
            self._group.addButton(row.radio, stage)
            self._rows.append(row)
            card_layout.addWidget(row)

        footer = QHBoxLayout()
        footer.setContentsMargins(0, 6, 0, 0)
        self.hint = make_label("No changes yet.", "dim", wrap=True)
        footer.addWidget(self.hint, 1)
        self.dirty_count = make_label("", "dim")
        footer.addWidget(self.dirty_count)
        card_layout.addLayout(footer)
        body.addWidget(card, 3)

        map_card = Card()
        map_layout = QVBoxLayout(map_card)
        map_layout.setContentsMargins(20, 16, 20, 16)
        map_layout.setSpacing(6)
        map_layout.addWidget(make_label("STAGE MAP", "overline"))
        map_layout.addWidget(
            make_label("Sensitivity across the five stages of this profile.", "muted", wrap=True)
        )
        self.stage_bars = DpiBars()
        map_layout.addWidget(self.stage_bars)
        self.map_hint = make_label("", "dim", wrap=True)
        map_layout.addWidget(self.map_hint)
        map_layout.addStretch(1)
        map_layout.addWidget(Divider())
        map_layout.addWidget(
            make_label(
                "Bars are scaled to the highest stage in this profile, so the shape of your "
                "sensitivity curve is easy to read at a glance.",
                "dim",
                wrap=True,
            )
        )
        body.addWidget(map_card, 2)
        outer.addLayout(body)
        outer.addStretch(1)

        self._show_empty("Waiting for device")

    # -- state -------------------------------------------------------------
    def apply_state(self, state: DeviceState) -> None:
        info: DpiInfo = state.dpi
        self._connected = True
        self._profile = info.profile
        self._loaded = {}
        self._loaded_active = info.active_stage
        self.profile_label.setText(f"Profile {info.profile + 1}")
        for row, stage in zip(self._rows, info.stages, strict=False):
            values = (stage.x_dpi, stage.y_dpi, bool(stage.link))
            self._loaded[stage.stage] = values
            row.load(values, selected=stage.stage == info.active_stage)
            row.set_editable(not self._busy)
        self.stage_bars.set_data(info.stages, info.active_stage)
        current = info.stage(info.active_stage) if info.active_stage is not None else None
        if current is not None:
            self.map_hint.setText(
                f"Stage {current.stage} is active at {current.x_dpi:,} DPI. "
                "Pick another radio button and apply to switch."
            )
        else:
            self.map_hint.setText("No active stage is reported by the mouse.")
        self._refresh_highlights()
        self._refresh_statuses()
        self._update_buttons()

    def apply_live_state(self, state: DeviceState) -> None:
        """Merge a background poll, keeping unsaved stage edits intact."""
        info: DpiInfo = state.dpi
        self._connected = True
        profile_changed = self._profile != info.profile
        self._profile = info.profile
        self.profile_label.setText(f"Profile {info.profile + 1}")
        selected = self._selected_active()
        follow_device = profile_changed or selected is None or selected == self._loaded_active
        target = info.active_stage if follow_device else selected
        loaded: dict[int, tuple[int, int, bool]] = {}
        for row, stage in zip(self._rows, info.stages, strict=False):
            values = (stage.x_dpi, stage.y_dpi, bool(stage.link))
            loaded[stage.stage] = values
            previous = self._loaded.get(stage.stage)
            keep_edits = (
                not profile_changed and previous is not None and row.values() != previous
            )
            if not keep_edits:
                row.load(values, selected=stage.stage == target)
            elif follow_device and row.radio.isChecked() != (stage.stage == target):
                blocked = row.radio.blockSignals(True)
                row.radio.setChecked(stage.stage == target)
                row.radio.blockSignals(blocked)
            row.set_editable(not self._busy)
        self._loaded = loaded
        self._loaded_active = info.active_stage
        self.stage_bars.set_data(info.stages, info.active_stage)
        current = info.stage(info.active_stage) if info.active_stage is not None else None
        if current is not None:
            self.map_hint.setText(
                f"Stage {current.stage} is active at {current.x_dpi:,} DPI. "
                "Pick another radio button and apply to switch."
            )
        else:
            self.map_hint.setText("No active stage is reported by the mouse.")
        self._refresh_highlights()
        self._refresh_statuses()
        self._update_buttons()

    def set_connected(self, connected: bool) -> None:
        self._connected = connected
        if not connected:
            self._show_empty("Not connected")
        self._update_buttons()

    def set_busy(self, busy: bool) -> None:
        self._busy = busy
        for row in self._rows:
            row.set_editable(self._connected and not busy)
        if not busy:
            self._refresh_statuses()
        self._update_buttons()

    # -- editing -----------------------------------------------------------
    def _on_changed(self) -> None:
        if not self._connected or self._busy:
            return
        self._refresh_highlights()
        self._refresh_statuses()
        self._update_buttons()

    def _selected_active(self) -> int | None:
        checked = self._group.checkedId()
        return checked if checked > 0 else None

    def _changes(self) -> dict[int, tuple[int, int, bool]]:
        changes: dict[int, tuple[int, int, bool]] = {}
        for stage, row in zip(range(1, 6), self._rows, strict=False):
            values = row.values()
            if self._loaded.get(stage) != values:
                changes[stage] = values
        return changes

    def _is_dirty(self) -> bool:
        return bool(self._changes()) or (
            self._selected_active() is not None and self._selected_active() != self._loaded_active
        )

    def _refresh_highlights(self) -> None:
        for row in self._rows:
            row.set_active_highlight(row.radio.isChecked())

    def _refresh_statuses(self) -> None:
        if not self._connected or self._profile is None:
            for row in self._rows:
                row.set_status("")
            return
        changes = self._changes()
        selected = self._selected_active()
        for stage, row in zip(range(1, 6), self._rows, strict=False):
            if stage in changes:
                row.set_status("Modified", "warning")
            elif stage == selected:
                row.set_status("Active" if stage == self._loaded_active else "Will activate", "accent")
            elif stage == self._loaded_active:
                row.set_status("Active", "dim")
            else:
                row.set_status("Saved", "dim")

    def _update_buttons(self) -> None:
        dirty = self._connected and self._is_dirty()
        self.apply_button.setEnabled(dirty and not self._busy)
        count = len(self._changes())
        active_changed = (
            self._selected_active() is not None and self._selected_active() != self._loaded_active
        )
        if not self._connected:
            self.hint.setText("Connect the mouse to read its stages.")
            self.dirty_count.setText("")
        elif dirty:
            parts = []
            if count:
                parts.append(f"{count} stage{'s' if count != 1 else ''} modified")
            if active_changed:
                parts.append("active stage changed")
            self.hint.setText("Press Apply to write the changes. A backup is taken before each write.")
            self.dirty_count.setText(" · ".join(parts).upper())
        else:
            self.hint.setText("The editor matches the mouse. Every write is verified by reading it back.")
            self.dirty_count.setText("")

    # -- actions -----------------------------------------------------------
    def _apply(self) -> None:
        if not self._connected or self._busy or self._profile is None or not self._is_dirty():
            return
        profile = self._profile
        changes = self._changes()
        selected = self._selected_active()
        active_changed = selected is not None and selected != self._loaded_active

        for stage, row in zip(range(1, 6), self._rows, strict=False):
            if stage in changes:
                row.set_status("Writing...", "accent")

        def work(mouse: Mouse) -> DeviceState:
            for stage, (x_dpi, y_dpi, link) in changes.items():
                mouse.dpi.set_stage(stage, x_dpi, y_dpi, link=link, profile=profile)
            if active_changed and selected is not None:
                mouse.dpi.set_active_stage(selected, profile=profile)
            return read_state(mouse)

        self.service.run(work, self._on_applied, label="Writing DPI stages...")

    def _on_applied(self, result: object) -> None:
        if isinstance(result, DeviceState):
            self.service.publish(result)
        self.apply_button.flash_success()
        self.message.emit("success", "DPI stages were written and verified.")

    # -- empty state -------------------------------------------------------
    def _show_empty(self, caption: str) -> None:
        self._profile = None
        self._loaded = {}
        self._loaded_active = None
        self.profile_label.setText(caption)
        self.stage_bars.set_data(None, None)
        self.map_hint.setText("Connect the mouse to see the sensitivity map.")
        for row in self._rows:
            row.set_empty()
            row.set_active_highlight(False)
            row.set_status("")
            row.set_editable(False)
        self.hint.setText("Connect the mouse to read its stages.")
        self.dirty_count.setText("")
        self._update_buttons()
