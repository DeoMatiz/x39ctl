"""Overview page: a live snapshot of the connected mouse."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from ..colors import color_to_hex
from ..protocol import PROFILE_COUNT
from ..transport import DeviceInfo
from . import theme
from .formatting import effect_name, is_experimental, mode_definition
from .painters import ColorOrb, DpiBars, MouseView
from .service import DeviceState
from .widgets import Card, PageHeader, StatTile, make_button, make_label


def _lighting_summary(state: DeviceState) -> tuple[str, str]:
    """Return (title, detail) for the active profile's lighting."""
    led_state = state.led.get(state.active_profile)
    title = effect_name(led_state)
    definition = mode_definition(led_state.mode_key)
    if led_state.mode_key == 7:
        return title, "Подсветка в этом профиле выключена."
    if definition is None:
        return title, f"Неизвестный эффект (C1={led_state.c1}, C2={led_state.c2})."
    bits: list[str] = []
    if definition.uses_brightness:
        bits.append(f"яркость {led_state.brightness}/9")
    if definition.uses_speed:
        bits.append(f"скорость {led_state.speed}/9")
    if not definition.uses_color:
        bits.append("цвет не используется")
    detail = ", ".join(bits) if bits else "нет настраиваемых параметров"
    return title, detail


class OverviewPage(QWidget):
    """Dashboard with headline tiles, the DPI chart and all lighting profiles."""

    backupRequested = Signal()
    refreshRequested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._connected = False
        self._busy = False

        outer = QVBoxLayout(self)
        outer.setContentsMargins(28, 24, 28, 24)
        outer.setSpacing(16)

        header = PageHeader(
            "Обзор",
            "Текущее состояние подключённой X-39 PRO: активный профиль, ступени чувствительности и подсветка.",
        )
        self.refresh_button = make_button("Обновить", variant="ghost", tooltip="Прочитать мышь заново")
        self.backup_button = make_button(
            "Сделать резервную копию",
            variant="primary",
            tooltip="Сохранить полный JSON-снимок в папку резервных копий",
        )
        self.refresh_button.clicked.connect(self.refreshRequested.emit)
        self.backup_button.clicked.connect(self.backupRequested.emit)
        header.add_action(self.refresh_button)
        header.add_action(self.backup_button)
        outer.addWidget(header)

        self.mouse_view = MouseView()
        self.mouse_view.setMinimumWidth(232)

        hero = Card()
        hero.setProperty("card", "hero")
        hero_layout = QHBoxLayout(hero)
        hero_layout.setContentsMargins(20, 16, 22, 18)
        hero_layout.setSpacing(22)
        hero_layout.addWidget(self.mouse_view, 0)

        hero_column = QVBoxLayout()
        hero_column.setContentsMargins(0, 0, 0, 0)
        hero_column.setSpacing(6)
        hero_column.addWidget(make_label("ПОДКЛЮЧЁННОЕ УСТРОЙСТВО", "overline"))
        self.device_name = make_label("X-39 PRO", "h2")
        self.device_caption = make_label("Ожидание мыши", "dim")
        hero_column.addWidget(self.device_name)
        hero_column.addWidget(self.device_caption)

        dots_row = QHBoxLayout()
        dots_row.setContentsMargins(0, 8, 0, 0)
        dots_row.setSpacing(14)
        self._profile_dots: list[tuple[QLabel, QLabel]] = []
        for index in range(PROFILE_COUNT):
            column = QVBoxLayout()
            column.setContentsMargins(0, 0, 0, 0)
            column.setSpacing(3)
            dot = QLabel()
            dot.setFixedSize(18, 18)
            tag = make_label(f"P{index + 1}", "dim")
            tag.setAlignment(Qt.AlignmentFlag.AlignCenter)
            column.addWidget(dot, 0, Qt.AlignmentFlag.AlignHCenter)
            column.addWidget(tag)
            dots_row.addLayout(column)
            self._profile_dots.append((dot, tag))
        dots_row.addStretch(1)
        hero_column.addLayout(dots_row)
        self.mouse_hint = make_label(
            "Нажмите на любую кнопку на мыши, чтобы открыть её привязку макроса.", "dim", wrap=True
        )
        hero_column.addWidget(self.mouse_hint)
        hero_column.addSpacing(4)

        tiles = QGridLayout()
        tiles.setContentsMargins(0, 0, 0, 0)
        tiles.setHorizontalSpacing(12)
        tiles.setVerticalSpacing(12)
        self.tile_profile = StatTile("Активный профиль")
        self.tile_dpi = StatTile("Чувствительность")
        self.tile_light = StatTile("Подсветка")
        self.tile_connection = StatTile("Соединение")
        tiles.addWidget(self.tile_profile, 0, 0)
        tiles.addWidget(self.tile_dpi, 0, 1)
        tiles.addWidget(self.tile_light, 1, 0)
        tiles.addWidget(self.tile_connection, 1, 1)
        hero_column.addLayout(tiles)
        hero_layout.addLayout(hero_column, 1)
        outer.addWidget(hero)

        middle = QHBoxLayout()
        middle.setSpacing(14)

        dpi_card = Card()
        dpi_layout = QVBoxLayout(dpi_card)
        dpi_layout.setContentsMargins(20, 16, 20, 14)
        dpi_layout.setSpacing(4)
        dpi_header = QHBoxLayout()
        dpi_header.addWidget(make_label("Ступени DPI", "h3"))
        dpi_header.addStretch(1)
        self.dpi_caption = make_label("", "dim")
        dpi_header.addWidget(self.dpi_caption)
        dpi_layout.addLayout(dpi_header)
        self.dpi_bars = DpiBars()
        dpi_layout.addWidget(self.dpi_bars)
        middle.addWidget(dpi_card, 3)

        light_card = Card()
        light_layout = QHBoxLayout(light_card)
        light_layout.setContentsMargins(20, 16, 20, 16)
        light_layout.setSpacing(14)
        self.orb = ColorOrb(104)
        light_layout.addWidget(self.orb, 0, Qt.AlignmentFlag.AlignVCenter)

        orb_column = QVBoxLayout()
        orb_column.setContentsMargins(0, 0, 0, 0)
        orb_column.setSpacing(4)
        self.light_title = make_label("-", "h2")
        hex_row = QHBoxLayout()
        hex_row.setContentsMargins(0, 0, 0, 0)
        hex_row.setSpacing(8)
        self.light_hex = make_label("#------", "chip")
        self.light_tag = make_label("ЭКСПЕРИМЕНТАЛЬНО", "tag-exp")
        hex_row.addWidget(self.light_hex)
        hex_row.addWidget(self.light_tag)
        hex_row.addStretch(1)
        self.light_detail = make_label("", "muted", wrap=True)
        orb_column.addWidget(make_label("ТЕКУЩАЯ ПОДСВЕТКА", "eyebrow"))
        orb_column.addWidget(self.light_title)
        orb_column.addLayout(hex_row)
        orb_column.addWidget(self.light_detail)
        orb_column.addStretch(1)
        light_layout.addLayout(orb_column, 1)
        middle.addWidget(light_card, 2)
        outer.addLayout(middle)

        profiles_card = Card()
        profiles_layout = QVBoxLayout(profiles_card)
        profiles_layout.setContentsMargins(20, 16, 20, 12)
        profiles_layout.setSpacing(10)
        profiles_header = QHBoxLayout()
        profiles_header.addWidget(make_label("Подсветка всех профилей", "h3"))
        profiles_header.addStretch(1)
        profiles_header.addWidget(make_label("У каждого профиля свой эффект и цвет.", "dim"))
        profiles_layout.addLayout(profiles_header)

        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(9)
        grid.setColumnStretch(1, 2)
        grid.setColumnStretch(2, 2)
        grid.setColumnStretch(3, 3)
        for col, caption in enumerate(("ПРОФИЛЬ", "ЭФФЕКТ", "ЦВЕТ", "ПАРАМЕТРЫ")):
            grid.addWidget(make_label(caption, "eyebrow"), 0, col)

        self._rows: list[dict[str, QLabel]] = []
        for index in range(PROFILE_COUNT):
            row = index + 1
            profile_label = make_label(f"Профиль {index + 1}", "h3")
            profile_label.setMinimumWidth(132)
            effect_label = make_label("-", "muted")
            colour_cell = QWidget()
            colour_layout = QHBoxLayout(colour_cell)
            colour_layout.setContentsMargins(0, 0, 0, 0)
            colour_layout.setSpacing(8)
            dot = QLabel()
            dot.setFixedSize(10, 10)
            hex_label = make_label("#------", "chip")
            colour_layout.addWidget(dot)
            colour_layout.addWidget(hex_label)
            colour_layout.addStretch(1)
            params_label = make_label("-", "dim")
            grid.addWidget(profile_label, row, 0)
            grid.addWidget(effect_label, row, 1)
            grid.addWidget(colour_cell, row, 2)
            grid.addWidget(params_label, row, 3)
            self._rows.append(
                {
                    "profile": profile_label,
                    "effect": effect_label,
                    "dot": dot,
                    "hex": hex_label,
                    "params": params_label,
                }
            )
        profiles_layout.addLayout(grid)
        outer.addWidget(profiles_card)
        outer.addStretch(1)

        self._show_empty("Ожидание мыши…")

    # -- state -------------------------------------------------------------
    def apply_state(self, state: DeviceState) -> None:
        self._connected = True
        active = state.active_profile
        info: DeviceInfo = state.info
        dpi = state.dpi
        led = state.led

        self.tile_profile.set(
            f"Профиль {active + 1}", "Активный встроенный профиль (из 5)", "Активный профиль"
        )
        stage = dpi.stage(dpi.active_stage) if dpi.active_stage is not None else None
        if stage is not None:
            self.tile_dpi.set(f"{stage.x_dpi:,}", f"Активна ступень DPI {stage.stage}", "Чувствительность")
        else:
            self.tile_dpi.set("Другая", "Активная ступень не сообщается", "Чувствительность")
        self.tile_connection.set(
            "Подключено",
            f"VID {info.vendor_id:04X} / PID {info.product_id:04X}",
            "Соединение",
        )
        self.tile_connection.setToolTip(info.product or "X-39 PRO")
        self.device_name.setText(info.product or "X-39 PRO")
        self.device_caption.setText(
            f"VID {info.vendor_id:04X} · PID {info.product_id:04X} · профиль {active + 1} из {PROFILE_COUNT}"
        )
        self.mouse_view.set_profile(active + 1)

        led_state = led.get(active)
        title, detail = _lighting_summary(state)
        definition = mode_definition(led_state.mode_key)
        uses_brightness = definition.uses_brightness if definition is not None else True
        orb_brightness = led_state.brightness if uses_brightness else 9
        self.tile_light.set(title, f"Профиль {active + 1} — {detail}", "Подсветка")

        self.dpi_caption.setText(f"Профиль {dpi.profile + 1} — активна ступень {dpi.active_stage or '-'}")
        self.dpi_bars.set_data(dpi.stages, dpi.active_stage)

        self.orb.set_state(
            led_state.color,
            led_state.mode_key,
            orb_brightness,
            led_state.speed,
            enabled=True,
        )
        self.mouse_view.set_lighting(
            led_state.color,
            led_state.mode_key,
            orb_brightness,
            led_state.speed,
            enabled=True,
        )
        self.light_title.setText(title)
        self.light_hex.setText(color_to_hex(led_state.color))
        self.light_tag.setVisible(is_experimental(led_state.mode_key))
        self.light_detail.setText(f"{detail}. Показано для профиля {active + 1}.")

        for index, (dot, _tag) in enumerate(self._profile_dots):
            profile_state = led.states[index]
            outline = theme.TEXT if index == active else theme.BORDER
            dot.setStyleSheet(
                f"background: {color_to_hex(profile_state.color)}; border-radius: 9px; border: 2px solid {outline};"
            )
            dot.setToolTip(
                f"Профиль {index + 1}: {effect_name(profile_state)} {color_to_hex(profile_state.color)}"
            )

        for index, row in enumerate(self._rows):
            profile_state = led.states[index]
            is_active = index == active
            row["profile"].setText(
                f"Профиль {index + 1}  /  активен" if is_active else f"Профиль {index + 1}"
            )
            row["profile"].setStyleSheet(f"color: {theme.ACCENT};" if is_active else "")
            row["effect"].setText(effect_name(profile_state))
            row["effect"].setStyleSheet(f"color: {theme.TEXT};" if is_active else "")
            row["dot"].setStyleSheet(f"background: {color_to_hex(profile_state.color)}; border-radius: 5px;")
            row["hex"].setText(color_to_hex(profile_state.color))
            profile_def = mode_definition(profile_state.mode_key)
            if profile_state.mode_key == 7:
                row["params"].setText("подсветка выключена")
            elif profile_def is None:
                row["params"].setText(f"сырые C1={profile_state.c1}, C2={profile_state.c2}")
            else:
                bits = []
                if profile_def.uses_brightness:
                    bits.append(f"яркость {profile_state.brightness}/9")
                if profile_def.uses_speed:
                    bits.append(f"скорость {profile_state.speed}/9")
                row["params"].setText(", ".join(bits) if bits else "нет настраиваемых параметров")
        self._update_buttons()

    def set_connected(self, connected: bool) -> None:
        self._connected = connected
        if not connected:
            self._show_empty("Нет подключения")
        self._update_buttons()

    def set_busy(self, busy: bool) -> None:
        self._busy = busy
        self._update_buttons()

    def _update_buttons(self) -> None:
        self.refresh_button.setEnabled(not self._busy)
        self.backup_button.setEnabled(self._connected and not self._busy)

    def _show_empty(self, caption: str) -> None:
        self.tile_profile.set("-", caption, "Активный профиль")
        self.tile_dpi.set("-", caption, "Чувствительность")
        self.tile_light.set("-", caption, "Подсветка")
        self.tile_connection.set("Не в сети" if caption == "Нет подключения" else "-", caption, "Соединение")
        self.dpi_caption.setText("Нет данных")
        self.dpi_bars.set_data(None, None)
        self.device_name.setText("X-39 PRO")
        self.device_caption.setText(caption)
        self.mouse_view.set_lighting((0, 0, 0), None, 0, 0, enabled=False)
        self.mouse_view.set_profile(1)
        self.orb.set_state((0, 0, 0), None, 0, 0, enabled=False)
        self.light_title.setText("Подсветка недоступна")
        self.light_hex.setText("#------")
        self.light_tag.hide()
        self.light_detail.setText("Подключите мышь, чтобы прочитать её состояние.")
        for dot, _tag in self._profile_dots:
            dot.setStyleSheet(
                f"background: {theme.BADGE_BG}; border-radius: 9px; border: 2px solid {theme.BORDER};"
            )
            dot.setToolTip("")
        for index, row in enumerate(self._rows):
            row["profile"].setText(f"Профиль {index + 1}")
            row["profile"].setStyleSheet("")
            row["effect"].setText("-")
            row["effect"].setStyleSheet("")
            row["dot"].setStyleSheet(f"background: {theme.BADGE_BG}; border-radius: 5px;")
            row["hex"].setText("#------")
            row["params"].setText("-")
