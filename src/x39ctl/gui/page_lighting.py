"""Lighting page: per-profile effect, colour, brightness and speed editor."""

from __future__ import annotations

import contextlib
from dataclasses import dataclass

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QButtonGroup,
    QColorDialog,
    QGridLayout,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..colors import color_to_hex, parse_color
from ..device import Mouse
from ..protocol import PROFILE_COUNT
from . import theme
from .formatting import (
    EFFECT_ORDER,
    effect_name,
    is_experimental,
    mode_definition,
    mode_description,
    mode_name,
)
from .painters import MouseView
from .service import DeviceService, DeviceState, read_state
from .widgets import (
    Card,
    Divider,
    LevelSlider,
    PageHeader,
    ProfileChip,
    SwatchRow,
    escape_mnemonic,
    make_action,
    make_button,
    make_label,
)


@dataclass
class _Draft:
    mode: int | str | None
    color: str
    brightness: int
    speed: int


class LightingPage(QWidget):
    """Editor for the RGB lighting of each onboard profile."""

    message = Signal(str, str)

    def __init__(self, service: DeviceService, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.service = service
        self._state: DeviceState | None = None
        self._connected = False
        self._busy = False
        self._loading = False
        self._profile = 0
        self._drafts: dict[int, _Draft] = {}
        self._mode_key: int | str | None = None

        outer = QVBoxLayout(self)
        outer.setContentsMargins(28, 24, 28, 24)
        outer.setSpacing(16)

        header = PageHeader(
            "Lighting",
            "Each onboard profile keeps its own effect, colour and speed. Pick a profile, tune it, then apply.",
        )
        self.revert_button = make_button("Revert", tooltip="Discard edits for this profile")
        self.apply_button = make_action(
            "Apply lighting", tooltip="Write the effect and verify it"
        )
        self.revert_button.clicked.connect(self._revert)
        self.apply_button.clicked.connect(self._apply)
        header.add_action(self.revert_button)
        header.add_action(self.apply_button)
        outer.addWidget(header)

        effect_card = Card()
        effect_layout = QVBoxLayout(effect_card)
        effect_layout.setContentsMargins(18, 15, 18, 17)
        effect_layout.setSpacing(12)

        chips = QHBoxLayout()
        chips.setContentsMargins(0, 0, 0, 0)
        chips.setSpacing(8)
        self._chip_group = QButtonGroup(self)
        self._chip_group.setExclusive(True)
        self._chips: list[ProfileChip] = []
        for index in range(PROFILE_COUNT):
            chip = ProfileChip(index)
            chip.clicked.connect(lambda _checked=False, value=index: self._select_profile(value))
            self._chip_group.addButton(chip, index)
            self._chips.append(chip)
            chips.addWidget(chip)
        chips.addStretch(1)
        self.active_hint = make_label("", "dim")
        chips.addWidget(self.active_hint)
        effect_layout.addLayout(chips)
        effect_layout.addWidget(Divider())

        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(8)
        self._effect_group = QButtonGroup(self)
        self._effect_group.setExclusive(True)
        self._effect_buttons: dict[int | str, QPushButton] = {}
        for index, key in enumerate(EFFECT_ORDER):
            button = QPushButton(escape_mnemonic(mode_name(key)))
            button.setCheckable(True)
            button.setProperty("effect", True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setToolTip(mode_description(key))
            button.setMinimumHeight(38)
            button.clicked.connect(lambda _checked=False, value=key: self._set_mode(value))
            self._effect_group.addButton(button)
            self._effect_buttons[key] = button
            grid.addWidget(button, index // 5, index % 5)
        for column in range(5):
            grid.setColumnStretch(column, 1)
        effect_layout.addLayout(grid)

        description_row = QHBoxLayout()
        description_row.setContentsMargins(0, 2, 0, 0)
        description_row.setSpacing(10)
        self.effect_description = make_label("", "muted", wrap=True)
        self.effect_tag = make_label("EXPERIMENTAL", "tag-exp")
        description_row.addWidget(self.effect_description, 1)
        description_row.addWidget(self.effect_tag, 0, Qt.AlignmentFlag.AlignTop)
        effect_layout.addLayout(description_row)
        outer.addWidget(effect_card)

        body = QHBoxLayout()
        body.setSpacing(14)

        tune_card = Card()
        tune_layout = QVBoxLayout(tune_card)
        tune_layout.setContentsMargins(20, 16, 20, 18)
        tune_layout.setSpacing(12)
        tune_layout.addWidget(make_label("Colour & intensity", "h3"))

        color_row = QHBoxLayout()
        color_row.setContentsMargins(0, 0, 0, 0)
        color_row.setSpacing(8)
        color_row.addWidget(make_label("COLOUR", "eyebrow"))
        self.color_edit = QLineEdit(theme.PALETTE[5])
        self.color_edit.setMaxLength(7)
        self.color_edit.setFixedWidth(112)
        self.color_edit.setToolTip("Hex colour, for example #FF6600")
        self.choose_button = make_button("Choose...", variant="ghost")
        color_row.addWidget(self.color_edit)
        color_row.addWidget(self.choose_button)
        color_row.addStretch(1)
        tune_layout.addLayout(color_row)
        self.color_hint = make_label("", "danger", wrap=True)
        self.color_hint.hide()
        tune_layout.addWidget(self.color_hint)

        self.swatches = SwatchRow()
        tune_layout.addWidget(self.swatches)

        self.brightness = LevelSlider("Brightness")
        self.speed = LevelSlider("Effect speed")
        tune_layout.addWidget(self.brightness)
        tune_layout.addWidget(self.speed)
        tune_layout.addStretch(1)
        tune_layout.addWidget(Divider())
        tune_hint = QHBoxLayout()
        tune_hint.setContentsMargins(0, 0, 0, 0)
        tune_hint.setSpacing(10)
        tune_hint.addWidget(make_label("TIP", "overline"), 0, Qt.AlignmentFlag.AlignTop)
        tune_hint.addWidget(
            make_label(
                "Colour, brightness and speed are stored per profile. Your edits are kept "
                "when you switch profiles above, so you can tune several before applying.",
                "dim",
                wrap=True,
            ),
            1,
        )
        tune_layout.addLayout(tune_hint)
        body.addWidget(tune_card, 3)

        preview_card = Card()
        preview_layout = QVBoxLayout(preview_card)
        preview_layout.setContentsMargins(20, 16, 20, 18)
        preview_layout.setSpacing(8)
        preview_layout.addWidget(make_label("LIVE PREVIEW", "overline"))
        self.preview_mouse = MouseView(interactive=False)
        self.preview_mouse.setFixedHeight(248)
        preview_layout.addWidget(self.preview_mouse)
        self.preview_name = make_label("-", "h2")
        self.preview_name.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self.preview_hex = make_label("#------", "chip")
        self.preview_hex.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self.preview_detail = make_label("", "dim", wrap=True)
        self.preview_detail.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        preview_layout.addWidget(self.preview_name)
        preview_layout.addWidget(self.preview_hex, 0, Qt.AlignmentFlag.AlignHCenter)
        preview_layout.addWidget(self.preview_detail)
        preview_layout.addStretch(1)
        body.addWidget(preview_card, 2)
        outer.addLayout(body)
        outer.addStretch(1)

        self.choose_button.clicked.connect(self._choose_color)
        self.color_edit.textChanged.connect(self._on_color_text)
        self.swatches.colorSelected.connect(self._on_swatch)
        self.brightness.valueChanged.connect(self._on_brightness)
        self.speed.valueChanged.connect(self._on_speed)
        self._show_empty()

    # -- state -------------------------------------------------------------
    def apply_state(self, state: DeviceState) -> None:
        self._connected = True
        self._state = state
        self._drafts.clear()
        active = state.active_profile
        self.active_hint.setText(f"Active onboard profile: {active + 1}")
        for index, chip in enumerate(self._chips):
            led_state = state.led.states[index]
            chip.set_info(led_state.color, effect_name(led_state), active=index == active)
        if not self._chips[self._profile].isChecked():
            self._profile = active
        self._chips[self._profile].setChecked(True)
        for chip in self._chips:
            chip.setEnabled(not self._busy)
        self._load_profile(self._profile)

    def apply_live_state(self, state: DeviceState) -> None:
        """Merge a background poll without discarding unsaved drafts."""
        self._connected = True
        old_device = self._device_draft(self._profile) if self._state is not None else None
        self._state = state
        active = state.active_profile
        self.active_hint.setText(f"Active onboard profile: {active + 1}")
        for index, chip in enumerate(self._chips):
            led_state = state.led.states[index]
            chip.set_info(led_state.color, effect_name(led_state), active=index == active)
            chip.setEnabled(not self._busy)
        self._chips[self._profile].setChecked(True)
        draft = self._draft()
        if draft is not None and not self._draft_dirty():
            self._drafts.pop(self._profile, None)
        new_device = self._device_draft(self._profile)
        if (
            self._draft() is None
            and new_device != old_device
            and (old_device is None or not self.color_edit.hasFocus())
        ):
            self._load_profile(self._profile)
        else:
            self._update_preview()
            self._update_buttons()

    def set_connected(self, connected: bool) -> None:
        self._connected = connected
        if not connected:
            self._show_empty()

    def set_busy(self, busy: bool) -> None:
        self._busy = busy
        for chip in self._chips:
            chip.setEnabled(self._connected and not busy)
        self._set_editor_enabled(self._connected and not busy)
        self._update_buttons()

    # -- editor ------------------------------------------------------------
    def _draft(self) -> _Draft | None:
        return self._drafts.get(self._profile)

    def _device_draft(self, profile: int) -> _Draft | None:
        if self._state is None:
            return None
        led = self._state.led.states[profile]
        return _Draft(led.mode_key, color_to_hex(led.color), led.brightness, led.speed)

    def _ensure_draft(self) -> _Draft:
        draft = self._draft()
        if draft is None:
            draft = self._device_draft(self._profile) or _Draft(0, theme.ON_ACCENT, 5, 5)
            self._drafts[self._profile] = draft
        return draft

    def _select_profile(self, profile: int) -> None:
        if not self._connected or self._busy or profile == self._profile:
            return
        self._profile = profile
        self._load_profile(profile)

    def _load_profile(self, profile: int) -> None:
        draft = self._drafts.get(profile) or self._device_draft(profile)
        if draft is None:
            return
        self._loading = True
        try:
            self._mode_key = draft.mode
            for key, button in self._effect_buttons.items():
                button.setChecked(key == draft.mode)
            self.color_edit.setText(draft.color)
            self.swatches.set_selected(draft.color)
            self.brightness.set_value(draft.brightness)
            self.speed.set_value(draft.speed)
            self._update_mode_controls()
            self._update_preview()
        finally:
            self._loading = False
        self._set_editor_enabled(self._connected and not self._busy)
        self._update_buttons()

    def _set_mode(self, key: int | str) -> None:
        if self._loading or not self._connected or self._busy:
            return
        self._mode_key = key
        self._ensure_draft().mode = key
        self._update_mode_controls()
        self._update_preview()
        self._update_buttons()

    def _on_color_text(self, text: str) -> None:
        valid = (
            len(text) == 7
            and text.startswith("#")
            and all(char in "0123456789abcdefABCDEF" for char in text[1:])
        )
        self.color_edit.setProperty("invalid", not valid)
        self.color_edit.style().unpolish(self.color_edit)
        self.color_edit.style().polish(self.color_edit)
        self.color_hint.setVisible(not valid)
        self.color_hint.setText(
            "Use #RRGGBB, for example #5B8CFF or #FF6600." if not valid else ""
        )
        if not valid or self._loading:
            return
        draft = self._ensure_draft()
        draft.color = text.upper()
        self.swatches.set_selected(text)
        self._update_preview()
        self._update_buttons()

    def _on_swatch(self, color: str) -> None:
        if self._connected and not self._busy:
            self.color_edit.setText(color)

    def _choose_color(self) -> None:
        draft = self._draft() or self._ensure_draft()
        current = QColor(draft.color)
        chosen = QColorDialog.getColor(current, self, "Pick a lighting colour")
        if chosen.isValid():
            self.color_edit.setText(chosen.name().upper())

    def _on_brightness(self, value: int) -> None:
        if not self._loading and self._connected:
            self._ensure_draft().brightness = value
            self._update_preview()
            self._update_buttons()

    def _on_speed(self, value: int) -> None:
        if not self._loading and self._connected:
            self._ensure_draft().speed = value
            self._update_preview()
            self._update_buttons()

    def _update_mode_controls(self) -> None:
        definition = mode_definition(self._mode_key)
        uses_color = definition.uses_color if definition is not None else True
        uses_brightness = definition.uses_brightness if definition is not None else True
        uses_speed = definition.uses_speed if definition is not None else True
        self.color_edit.setEnabled(uses_color and self._connected and not self._busy)
        self.choose_button.setEnabled(uses_color and self._connected and not self._busy)
        self.swatches.setEnabled(uses_color)
        if uses_brightness:
            draft = self._draft() or self._device_draft(self._profile)
            if draft is not None:
                self.brightness.set_value(draft.brightness)
        else:
            self.brightness.set_value(9)
        self.brightness.set_available(uses_brightness, "This effect always runs at full brightness.")
        self.speed.set_available(uses_speed, "This effect has a fixed speed.")
        self.effect_description.setText(mode_description(self._mode_key))
        self.effect_tag.setVisible(is_experimental(self._mode_key))

    def _update_preview(self) -> None:
        draft = self._draft() or self._device_draft(self._profile)
        if draft is None:
            return
        definition = mode_definition(self._mode_key)
        uses_color = definition.uses_color if definition is not None else True
        uses_brightness = definition.uses_brightness if definition is not None else True
        uses_speed = definition.uses_speed if definition is not None else True
        color = parse_color(theme.ON_ACCENT)
        with contextlib.suppress(ValueError):
            color = parse_color(draft.color)
        brightness = draft.brightness if uses_brightness else 9
        speed = draft.speed if uses_speed else 0
        enabled = self._mode_key not in (None, 7)
        self.preview_mouse.set_lighting(color, self._mode_key, brightness, speed, enabled=enabled)
        self.preview_mouse.set_profile(self._profile + 1)
        self.preview_name.setText(
            mode_name(self._mode_key) if self._mode_key is not None else "Unknown effect"
        )
        self.preview_hex.setText(color_to_hex(color))
        bits = [f"profile {self._profile + 1}"]
        if uses_brightness:
            bits.append(f"brightness {brightness}/9")
        if uses_speed:
            bits.append(f"speed {speed}/9")
        if not uses_color:
            bits.append("colour ignored")
        self.preview_detail.setText(", ".join(bits).capitalize())

    def _draft_dirty(self) -> bool:
        draft = self._draft()
        device = self._device_draft(self._profile)
        if draft is None or device is None:
            return False
        definition = mode_definition(draft.mode)
        uses_brightness = definition.uses_brightness if definition is not None else True
        uses_speed = definition.uses_speed if definition is not None else True
        current = (
            draft.mode,
            draft.color.upper(),
            draft.brightness if uses_brightness else 9,
            draft.speed if uses_speed else 0,
        )
        device_def = mode_definition(device.mode)
        device_brightness = device_def.uses_brightness if device_def is not None else True
        device_speed = device_def.uses_speed if device_def is not None else True
        saved = (
            device.mode,
            device.color.upper(),
            device.brightness if device_brightness else 9,
            device.speed if device_speed else 0,
        )
        return current != saved

    def _update_buttons(self) -> None:
        dirty = self._connected and self._draft_dirty()
        self.apply_button.setEnabled(dirty and not self._busy)
        self.revert_button.setEnabled(dirty and not self._busy)
        self.revert_button.setVisible(dirty)

    def _set_editor_enabled(self, enabled: bool) -> None:
        for button in self._effect_buttons.values():
            button.setEnabled(enabled)
        self.color_edit.setEnabled(enabled)
        self.choose_button.setEnabled(enabled)
        self.swatches.setEnabled(enabled)
        self.brightness.setEnabled(enabled)
        self.speed.setEnabled(enabled)

    # -- actions -----------------------------------------------------------
    def _apply(self) -> None:
        draft = self._draft()
        if not self._connected or self._busy or draft is None or draft.mode is None:
            return
        profile = self._profile
        definition = mode_definition(draft.mode)
        brightness = draft.brightness if definition is None or definition.uses_brightness else 9
        speed = draft.speed if definition is None or definition.uses_speed else 0
        mode = draft.mode
        color = draft.color

        def work(mouse: Mouse) -> DeviceState:
            mouse.led.set(mode=mode, color=color, brightness=brightness, speed=speed, profile=profile)
            return read_state(mouse)

        self.service.run(work, self._on_applied, label=f"Writing profile {profile + 1} lighting...")

    def _on_applied(self, result: object) -> None:
        self._drafts.pop(self._profile, None)
        if not isinstance(result, DeviceState):
            return
        self.service.publish(result)
        self.apply_button.flash_success("Applied")
        self.message.emit("success", "Lighting was written and verified.")

    def _revert(self) -> None:
        self._drafts.pop(self._profile, None)
        self._load_profile(self._profile)

    # -- empty state -------------------------------------------------------
    def _show_empty(self) -> None:
        self._state = None
        self._mode_key = None
        self._drafts.clear()
        self.active_hint.setText("No device")
        for chip in self._chips:
            chip.set_info(theme.EMPTY_RGB, "unavailable", active=False)
            chip.setEnabled(False)
        for button in self._effect_buttons.values():
            button.setChecked(False)
            button.setEnabled(False)
        self._set_editor_enabled(False)
        self.effect_description.setText("Connect the mouse to read its lighting.")
        self.effect_tag.hide()
        self.preview_mouse.set_lighting((0, 0, 0), None, 0, 0, enabled=False)
        self.preview_mouse.set_profile(self._profile + 1)
        self.preview_name.setText("Lighting unavailable")
        self.preview_hex.setText("#------")
        self.preview_detail.setText("No device")
        self._update_buttons()
