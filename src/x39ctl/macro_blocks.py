"""Semantic blocks for the macro editor (pure helpers, no Qt).

The hardware stores every macro as a flat list of 3-byte events. The GUI
presents each event as a human-readable block — a mouse-button press, a
keyboard key, a delay or a relative mouse move — and this module converts
between the two views. Events the editor does not understand are classified
as ``raw`` and kept verbatim.

Encodings recovered from the vendor program (``RDCfg.exe``):

* mouse button down: Map 129 (``0x81``), DataL = button code, DataH = 0
* mouse button up:   Map 1, DataL = button code, DataH = 0
* mouse move:        Map 2, DataL = signed X, DataH = signed Y
* keyboard key down: Map 132 (``0x84``), DataL = HID usage, DataH = 0
* keyboard key up:   Map 4, DataL = HID usage, DataH = 0
* delay:             Map 6, ``10 * ((DataH << 8) | DataL)`` milliseconds
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from .macro import MACRO_DELAY_MAP, MacroEvent

# --------------------------------------------------------------------------- #
# Constants
# --------------------------------------------------------------------------- #
MOUSE_DOWN_MAP = 129
MOUSE_UP_MAP = 1
MOUSE_MOVE_MAP = 2
KEY_DOWN_MAP = 132
KEY_UP_MAP = 4

MOUSE_BUTTON_NAMES: dict[int, str] = {
    1: "Left",
    2: "Right",
    4: "Middle",
    8: "Back",
    16: "Forward",
}

#: Vendor button order (left, middle, right, back, forward) with wire codes.
MOUSE_BUTTONS: tuple[tuple[int, str], ...] = (
    (1, "Left"),
    (4, "Middle"),
    (2, "Right"),
    (8, "Back"),
    (16, "Forward"),
)

#: USB HID Keyboard/Keypad page (0x07) usages for the keys a macro can emit.
HID_KEY_NAMES: dict[int, str] = {
    **{0x04 + offset: chr(ord("A") + offset) for offset in range(26)},
    **{0x1E + offset: str((offset + 1) % 10) for offset in range(10)},
    0x28: "Enter",
    0x29: "Esc",
    0x2A: "Backspace",
    0x2B: "Tab",
    0x2C: "Space",
    0x2D: "Minus",
    0x2E: "Equals",
    0x2F: "Left Bracket",
    0x30: "Right Bracket",
    0x31: "Backslash",
    0x32: "Non-US Hash",
    0x33: "Semicolon",
    0x34: "Quote",
    0x35: "Grave",
    0x36: "Comma",
    0x37: "Period",
    0x38: "Slash",
    0x39: "Caps Lock",
    **{0x3A + offset: f"F{offset + 1}" for offset in range(12)},
    0x46: "Print Screen",
    0x47: "Scroll Lock",
    0x48: "Pause",
    0x49: "Insert",
    0x4A: "Home",
    0x4B: "Page Up",
    0x4C: "Delete",
    0x4D: "End",
    0x4E: "Page Down",
    0x4F: "Right",
    0x50: "Left",
    0x51: "Down",
    0x52: "Up",
    0x53: "Num Lock",
    0x54: "Keypad /",
    0x55: "Keypad *",
    0x56: "Keypad -",
    0x57: "Keypad +",
    0x58: "Keypad Enter",
    **{0x59 + offset: f"Keypad {offset + 1}" for offset in range(9)},
    0x62: "Keypad 0",
    0x63: "Keypad .",
    0x64: "Non-US Backslash",
    0x65: "Menu",
    0x66: "Power",
    0x67: "Keypad =",
    **{0x68 + offset: f"F{offset + 13}" for offset in range(12)},
    0x74: "Execute",
    0x75: "Help",
    0x76: "Menu",
    0x77: "Select",
    0x78: "Stop",
    0x79: "Again",
    0x7A: "Undo",
    0x7B: "Cut",
    0x7C: "Copy",
    0x7D: "Paste",
    0x7E: "Find",
    0x7F: "Mute",
    0x80: "Volume Up",
    0x81: "Volume Down",
    0xE0: "Left Ctrl",
    0xE1: "Left Shift",
    0xE2: "Left Alt",
    0xE3: "Left GUI",
    0xE4: "Right Ctrl",
    0xE5: "Right Shift",
    0xE6: "Right Alt",
    0xE7: "Right GUI",
}

#: Maximum delay the Map-6 encoding can hold (0xFFFF units of 10 ms).
MAX_DELAY_MS = 0xFFFF * 10
MIN_MOVE_PX = -128
MAX_MOVE_PX = 127


# --------------------------------------------------------------------------- #
# Names / conversions
# --------------------------------------------------------------------------- #
def mouse_button_name(code: int) -> str:
    """Friendly name for a vendor mouse-button code."""
    return MOUSE_BUTTON_NAMES.get(code, f"Button 0x{code:02X}")


def key_name(usage: int) -> str:
    """Friendly name for a HID keyboard usage."""
    return HID_KEY_NAMES.get(usage, f"Usage 0x{usage:02X}")


def signed_byte(value: int) -> int:
    """Interpret a byte (0..255) as a signed 8-bit integer (-128..127)."""
    return value - 256 if value >= 128 else value


def _signed_byte_byte(value: int) -> int:
    return value & 0xFF


# --------------------------------------------------------------------------- #
# Event builders
# --------------------------------------------------------------------------- #
def _validate_byte(name: str, value: int) -> None:
    if not isinstance(value, int) or isinstance(value, bool) or not 0 <= value <= 0xFF:
        raise ValueError(f"{name} must be a byte (0..255), got {value!r}")


def delay_event(ms: int) -> MacroEvent:
    """Map-6 delay event for *ms* milliseconds.

    The hardware stores delays in 10 ms units, so the value is rounded to the
    nearest 10 ms (a positive delay never collapses to zero).
    """
    if not isinstance(ms, int) or isinstance(ms, bool) or ms < 0:
        raise ValueError(f"delay must be a non-negative number of milliseconds, got {ms!r}")
    units = (ms + 5) // 10
    if ms > 0:
        units = max(1, units)
    units = min(0xFFFF, units)
    return MacroEvent(MACRO_DELAY_MAP, units & 0xFF, units >> 8)


def delay_units(ms: int) -> int:
    """Number of 10 ms units a Map-6 delay of *ms* milliseconds occupies."""
    if not isinstance(ms, int) or isinstance(ms, bool) or ms < 0:
        raise ValueError(f"delay must be a non-negative number of milliseconds, got {ms!r}")
    units = (ms + 5) // 10
    if ms > 0:
        units = max(1, units)
    return min(0xFFFF, units)


def mouse_down_event(code: int) -> MacroEvent:
    """Mouse button down (Map 129, DataL = button code)."""
    return MacroEvent(MOUSE_DOWN_MAP, code, 0)


def mouse_up_event(code: int) -> MacroEvent:
    """Mouse button up (Map 1, DataL = button code)."""
    return MacroEvent(MOUSE_UP_MAP, code, 0)


def move_event(dx: int, dy: int) -> MacroEvent:
    """Relative mouse move (Map 2; X in DataL, Y in DataH, signed bytes)."""
    for name, value in (("dx", dx), ("dy", dy)):
        if not isinstance(value, int) or isinstance(value, bool) or not -128 <= value <= MAX_MOVE_PX:
            raise ValueError(f"{name} must be between -128 and {MAX_MOVE_PX} px, got {value!r}")
    return MacroEvent(MOUSE_MOVE_MAP, _signed_byte_byte(dx), _signed_byte_byte(dy))


def key_down_event(usage: int) -> MacroEvent:
    """Keyboard key down (Map 132, DataL = HID usage)."""
    return MacroEvent(KEY_DOWN_MAP, usage, 0)


def key_up_event(usage: int) -> MacroEvent:
    """Keyboard key up (Map 4, DataL = HID usage)."""
    return MacroEvent(KEY_UP_MAP, usage, 0)


def mouse_click_events(code: int, hold_ms: int = 0) -> tuple[MacroEvent, ...]:
    """Down + (optional delay) + up for one mouse button."""
    events = [mouse_down_event(code)]
    if hold_ms > 0:
        events.append(delay_event(hold_ms))
    events.append(mouse_up_event(code))
    return tuple(events)


def key_press_events(usage: int, hold_ms: int = 0) -> tuple[MacroEvent, ...]:
    """Down + (optional delay) + up for one keyboard key."""
    events = [key_down_event(usage)]
    if hold_ms > 0:
        events.append(delay_event(hold_ms))
    events.append(key_up_event(usage))
    return tuple(events)


def total_delay_ms(events: Iterable[MacroEvent]) -> int:
    """Sum of all Map-6 waits in *events*."""
    return sum(event.delay_ms or 0 for event in events)


# --------------------------------------------------------------------------- #
# Classification
# --------------------------------------------------------------------------- #
@dataclass(frozen=True, slots=True)
class BlockInfo:
    """Display metadata for one macro event."""

    category: str  # "mouse" | "key" | "delay" | "move" | "raw"
    badge: str  # short label painted in the coloured badge
    title: str  # one-line human-readable description
    edit_kind: str  # which BlockDialog layout edits this event


def _move_title(dx: int, dy: int) -> str:
    if dx == 0 and dy == 0:
        return "Move mouse 0 px"
    if dy == 0:
        direction = "right" if dx > 0 else "left"
        return f"Move mouse {direction} {abs(dx)} px"
    if dx == 0:
        direction = "down" if dy > 0 else "up"
        return f"Move mouse {direction} {abs(dy)} px"
    return f"Move mouse X {dx:+d}, Y {dy:+d} px"


def classify_event(event: MacroEvent) -> BlockInfo:
    """Describe *event* as an editable block."""
    if event.map == MACRO_DELAY_MAP:
        return BlockInfo("delay", "WAIT", f"Delay {event.delay_ms} ms", "delay")
    if event.data_hi == 0 and event.map in (MOUSE_DOWN_MAP, MOUSE_UP_MAP):
        name = mouse_button_name(event.data_lo)
        action = "down" if event.map == MOUSE_DOWN_MAP else "up"
        return BlockInfo("mouse", "BTN", f"Mouse {name} button {action}", "mouse")
    if event.map == MOUSE_MOVE_MAP:
        dx = signed_byte(event.data_lo)
        dy = signed_byte(event.data_hi)
        return BlockInfo("move", "MOVE", _move_title(dx, dy), "move")
    if event.data_hi == 0 and event.map in (KEY_DOWN_MAP, KEY_UP_MAP):
        name = key_name(event.data_lo)
        action = "down" if event.map == KEY_DOWN_MAP else "up"
        return BlockInfo("key", "KEY", f"Key {name} {action}", "key")
    return BlockInfo("raw", "RAW", f"Raw event · map {event.map}", "raw")


def block_titles(events: Iterable[MacroEvent]) -> list[str]:
    """Short titles for *events* (handy for summaries and tests)."""
    return [classify_event(event).title for event in events]


def is_move_event(event: MacroEvent) -> bool:
    return event.map == MOUSE_MOVE_MAP


def event_kind(event: MacroEvent) -> str:
    """Short category of *event*: mouse, key, move, delay or raw."""
    return classify_event(event).category


def summarize_events(events: Iterable[MacroEvent], limit: int = 3) -> str:
    """Compact one-line summary such as ``Left click → 250 ms → X key``."""
    titles = [classify_event(event).title for event in events]
    if not titles:
        return "Empty"
    shown = titles[:limit]
    text = " → ".join(shown)
    if len(titles) > limit:
        text += f" … +{len(titles) - limit}"
    return text


__all__: Sequence[str] = (
    "HID_KEY_NAMES",
    "KEY_DOWN_MAP",
    "KEY_UP_MAP",
    "MAX_DELAY_MS",
    "MAX_MOVE_PX",
    "MIN_MOVE_PX",
    "MOUSE_BUTTONS",
    "MOUSE_BUTTON_NAMES",
    "MOUSE_DOWN_MAP",
    "MOUSE_MOVE_MAP",
    "MOUSE_UP_MAP",
    "BlockInfo",
    "block_titles",
    "classify_event",
    "delay_event",
    "delay_units",
    "event_kind",
    "is_move_event",
    "key_down_event",
    "key_name",
    "key_press_events",
    "key_up_event",
    "mouse_button_name",
    "mouse_click_events",
    "mouse_down_event",
    "mouse_up_event",
    "move_event",
    "signed_byte",
    "summarize_events",
    "total_delay_ms",
)
