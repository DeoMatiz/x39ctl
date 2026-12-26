"""Human-friendly names and descriptions shared by the GUI pages."""

from __future__ import annotations

from typing import Final

from ..macro import (
    MACRO_DELAY_MAP,
    SINGLE_KEY_USAGE_NAMES,
    ButtonBinding,
    ButtonRef,
    MacroEvent,
)
from ..macro_blocks import (
    HID_KEY_NAMES,
    KEY_DOWN_MAP,
    KEY_UP_MAP,
    MOUSE_DOWN_MAP,
    MOUSE_MOVE_MAP,
    MOUSE_UP_MAP,
    signed_byte,
)
from ..protocol import EXTRA_MODES, MODES, LedMode, LedState

#: Display names for every effect key.
MODE_NAMES: Final[dict[int | str, str]] = {
    0: "Дыхание",
    1: "Радуга",
    2: "Статический",
    3: "Режим 3",
    4: "Режим 4",
    5: "Режим 5",
    6: "Вспышка",
    7: "Выключено",
    8: "Режим 8",
    "static_dim": "Тусклый статический",
}

#: Effects that exist in the firmware but are not exposed by the vendor UI.
EXPERIMENTAL_KEYS: Final[frozenset[int | str]] = frozenset({3, 4, 5, 8, "static_dim"})

#: Order in which effects appear in the lighting picker.
EFFECT_ORDER: Final[tuple[int | str, ...]] = (0, 1, 2, 6, 7, 3, 4, 5, 8, "static_dim")

MODE_DESCRIPTIONS: Final[dict[int | str, str]] = {
    0: "Плавно пульсирует выбранным цветом. Яркость и скорость регулируются.",
    1: "Переливается всеми цветами радуги. Выбранный цвет сохраняется, но не отображается.",
    2: "Ровный свет выбранным цветом на полной яркости.",
    3: "Экспериментальный эффект прошивки. Принимает цвет, яркость и скорость.",
    4: "Экспериментальный эффект прошивки, не описанный производителем.",
    5: "Экспериментальный эффект прошивки, не описанный производителем.",
    6: "Мигает выбранным цветом. Скорость задаёт частоту вспышек.",
    7: "Выключает подсветку в этом профиле.",
    8: "Экспериментальный эффект прошивки с цветом, яркостью и скоростью.",
    "static_dim": "Экспериментальный: ровный свет по ползунку яркости (без скорости).",
}


def mode_name(key: int | str | None) -> str:
    """Return the display name of an effect key."""
    if key is None:
        return "Неизвестный эффект"
    return MODE_NAMES.get(key, str(key))


def effect_name(state: LedState) -> str:
    """Display name for a parsed LED state, including unknown firmware pairs."""
    if state.mode_key is None:
        return f"Неизвестный ({state.c1},{state.c2})"
    return mode_name(state.mode_key)


def mode_description(key: int | str | None) -> str:
    """One-line explanation of an effect."""
    if key is None:
        return (
            "Мышь сообщает эффект, которого нет в известной таблице. Выберите другой эффект, "
            "чтобы заменить его, или оставьте как есть."
        )
    return MODE_DESCRIPTIONS.get(key, "")


def is_experimental(key: int | str | None) -> bool:
    """Whether an effect key is one of the experimental firmware modes."""
    return key in EXPERIMENTAL_KEYS


def mode_definition(key: int | str | None) -> LedMode | None:
    """Look up the firmware definition of an effect key."""
    if isinstance(key, int):
        return MODES.get(key)
    if isinstance(key, str):
        return EXTRA_MODES.get(key)
    return None


# --------------------------------------------------------------------------- #
# Buttons, keys and macro blocks (Russian GUI wording)
# --------------------------------------------------------------------------- #
BUTTON_FUNCTION_NAMES_RU: Final[dict[int, str]] = {
    0x81: "левый клик",
    0x82: "правый клик",
    0x83: "клик колесом",
    0x99: "кнопка Fire",
    0x8A: "DPI +",
    0x89: "DPI -",
    0x8B: "прокрутка вверх",
    0x8C: "прокрутка вниз",
    0x8D: "переключение профиля",
}

_GROUP_NAMES_RU: Final[dict[str, str]] = {
    "main": "основная",
    "side": "боковая",
    "extra": "доп.",
}

#: Russian names of the five HID mouse buttons, in vendor order.
MOUSE_BUTTONS_RU: Final[tuple[tuple[int, str], ...]] = tuple(
    (code, name) for code, name in ((1, "Левая"), (4, "Средняя"), (2, "Правая"), (8, "Назад"), (16, "Вперёд"))
)

_MOUSE_BUTTONS_BY_CODE: Final[dict[int, str]] = {
    1: "левая",
    2: "правая",
    4: "средняя",
    8: "назад",
    16: "вперёд",
}

#: Russian display names for USB HID keyboard usages whose English name is a word.
_KEY_NAMES_RU: Final[dict[int, str]] = {
    0x2C: "Пробел",
    0x2D: "Минус",
    0x2E: "Равно",
    0x2F: "[",
    0x30: "]",
    0x31: "\\",
    0x32: "#",
    0x33: ";",
    0x34: "'",
    0x35: "`",
    0x36: ",",
    0x37: ".",
    0x38: "/",
    0x39: "Caps Lock",
    0x46: "Print Screen",
    0x47: "Scroll Lock",
    0x48: "Pause",
    0x49: "Insert",
    0x4A: "Home",
    0x4B: "Page Up",
    0x4C: "Delete",
    0x4D: "End",
    0x4E: "Page Down",
    0x4F: "→",
    0x50: "←",
    0x51: "↓",
    0x52: "↑",
    0x53: "Num Lock",
    0x54: "Num /",
    0x55: "Num *",
    0x56: "Num -",
    0x57: "Num +",
    0x58: "Num Enter",
    **{0x59 + offset: f"Num {offset + 1}" for offset in range(9)},
    0x62: "Num 0",
    0x63: "Num .",
    0x64: "\\ (не US)",
    0x65: "Меню",
    0x66: "Питание",
    0x67: "Num =",
    0x74: "Выполнить",
    0x75: "Справка",
    0x76: "Меню",
    0x77: "Выбрать",
    0x78: "Стоп",
    0x79: "Снова",
    0x7A: "Отменить",
    0x7B: "Вырезать",
    0x7C: "Копировать",
    0x7D: "Вставить",
    0x7E: "Найти",
    0x7F: "Без звука",
    0x80: "Громкость +",
    0x81: "Громкость -",
    0xE0: "Левый Ctrl",
    0xE1: "Левый Shift",
    0xE2: "Левый Alt",
    0xE3: "Левый Win",
    0xE4: "Правый Ctrl",
    0xE5: "Правый Shift",
    0xE6: "Правый Alt",
    0xE7: "Правый Win",
}


def plural_ru(count: int, one: str, few: str, many: str) -> str:
    """Pick the Russian plural form for *count* (1 событие, 2 события, 5 событий)."""
    tail = abs(count) % 100
    last = tail % 10
    if 11 <= tail <= 19:
        return many
    if last == 1:
        return one
    if 2 <= last <= 4:
        return few
    return many


def events_label(count: int) -> str:
    """``3 события`` / ``1 событие`` / ``5 событий``."""
    return f"{count} {plural_ru(count, 'событие', 'события', 'событий')}"


def button_name_ru(ref: ButtonRef) -> str:
    """Russian physical button name, e.g. ``боковая 5`` or ``основная 4``."""
    return f"{_GROUP_NAMES_RU.get(ref.group, ref.group)} {ref.number}"


def binding_label_ru(binding: ButtonBinding) -> str:
    """Russian description of a factory/opaque button entry (mirrors ``ButtonBinding.label``)."""
    if binding.macro is not None:
        suffix = "" if binding.macro.loops == 1 else f", повторов {binding.macro.loops}"
        return f"макрос, ячейка {binding.macro.slot}{suffix}"
    if binding.repeat_flag is not None:
        return f"макрос (флаг повтора 0x{binding.repeat_flag:02X}, сохранён)"
    if binding.function is not None:
        if binding.function == 0x90 and binding.raw[1] == 0 and binding.raw[3] == 0:
            usage = binding.raw[2]
            name = SINGLE_KEY_USAGE_NAMES.get(usage)
            if name is not None:
                return f"клавиша {name}" if name.isdigit() else name.replace("keypad", "цифр.")
            return f"одиночная клавиша, usage 0x{usage:02X}"
        name = BUTTON_FUNCTION_NAMES_RU.get(binding.function)
        if name:
            return name
        return f"функция 0x{binding.function:02X}"
    return f"сырые байты {binding.raw.hex(' ')}"


def hid_key_display(usage: int) -> str:
    """Russian display name of a HID keyboard usage (letters, digits and F-keys stay Latin)."""
    name = _KEY_NAMES_RU.get(usage)
    if name is not None:
        return name
    return HID_KEY_NAMES.get(usage, f"Usage 0x{usage:02X}")


def hid_key_items() -> list[tuple[int, str]]:
    """``(usage, Russian name)`` pairs for the macro block key picker."""
    return [(usage, hid_key_display(usage)) for usage in HID_KEY_NAMES]


def mouse_button_items() -> list[tuple[int, str]]:
    """``(code, Russian name)`` pairs for the macro block mouse-button picker."""
    return list(MOUSE_BUTTONS_RU)


def mouse_button_display(code: int) -> str:
    """Russian name of a vendor mouse-button code inside a macro event."""
    return _MOUSE_BUTTONS_BY_CODE.get(code, f"кнопка 0x{code:02X}")


def block_title_ru(event: MacroEvent) -> str:
    """One-line Russian title of a macro event (the GUI counterpart of ``classify_event``)."""
    if event.map == MACRO_DELAY_MAP:
        return f"Задержка {event.delay_ms} мс"
    if event.data_hi == 0 and event.map in (MOUSE_DOWN_MAP, MOUSE_UP_MAP):
        action = "нажата" if event.map == MOUSE_DOWN_MAP else "отпущена"
        return f"Мышь: {mouse_button_display(event.data_lo)} {action}"
    if event.map == MOUSE_MOVE_MAP:
        dx = signed_byte(event.data_lo)
        dy = signed_byte(event.data_hi)
        if dx == 0 and dy == 0:
            return "Мышь: сдвиг 0 px"
        if dy == 0:
            return f"Мышь: {'вправо' if dx > 0 else 'влево'} {abs(dx)} px"
        if dx == 0:
            return f"Мышь: {'вниз' if dy > 0 else 'вверх'} {abs(dy)} px"
        return f"Мышь: X {dx:+d}, Y {dy:+d} px"
    if event.data_hi == 0 and event.map in (KEY_DOWN_MAP, KEY_UP_MAP):
        action = "нажата" if event.map == KEY_DOWN_MAP else "отпущена"
        return f"Клавиша {hid_key_display(event.data_lo)}: {action}"
    return f"Сырое событие · map {event.map}"
