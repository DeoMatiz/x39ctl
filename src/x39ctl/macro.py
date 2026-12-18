"""Pure helpers for button maps and hardware macros (Report ``0x04``).

Everything in this module is side-effect free so the encodings can be
unit-tested without a mouse. All multi-byte values on the wire are
little-endian.

Wire layout summary
-------------------
* A profile button map is a 175-byte (``0xAF``) payload stored at
  :data:`PROFILE_ADDRESSES`. The four-byte entry for physical button *b*
  (1..6) lives at payload offset ``66 + 4 * (b - 1)``. Bytes outside the
  button table are preserved by read-modify-write.
* A macro slot is a 200-byte (``0xC8``) payload stored at
  :func:`macro_slot_address` (slots 1..20). It contains a sequence of 3-byte
  events ``(map, data_lo, data_hi)``. An unprogrammed slot reads back as 200
  ``0xFF`` bytes; an empty macro is stored as the ``06 01 00`` marker.
* A button bound to a macro has the entry ``91 <slot-1> <loops> 00``.
  Entries with the vendor repeat flags (``91 40 FF FF`` / ``91 80 FF FF``)
  are decoded as opaque and preserved verbatim.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

# --------------------------------------------------------------------------- #
# Constants
# --------------------------------------------------------------------------- #
MACRO_SLOT_COUNT: Final = 20
MACRO_ADDRESS_BASE: Final = 0x0478
MACRO_RECORD_SIZE: Final = 0xC8
MACRO_PAYLOAD_SIZE: Final = 0xC8
MACRO_SLOT_SIZE: Final = 0xC8

BUTTON_MAP_SIZE: Final = 0xAF
BUTTON_TABLE_OFFSET: Final = 66
BUTTON_COUNT: Final = 6

MACRO_MARKER: Final = 0x91
MACRO_REPEAT_DOWN: Final = 0x40
MACRO_REPEAT_UNTIL: Final = 0x80
MACRO_UNPROGRAMMED: Final = 0xFF

#: Vendor separator/terminator inserted after every four events.
MACRO_TRAILER: Final = bytes((0x06, 0x01, 0x00))

#: Factory function entries for physical buttons 1..6 (seen on profiles 1..4).
DEFAULT_BUTTON_ENTRIES: Final[tuple[bytes, ...]] = (
    bytes((0x81, 0x00, 0x00, 0x00)),
    bytes((0x82, 0x00, 0x00, 0x00)),
    bytes((0x83, 0x00, 0x00, 0x00)),
    bytes((0x99, 0x81, 0x03, 0x0A)),
    bytes((0x8A, 0x00, 0x00, 0x00)),
    bytes((0x89, 0x00, 0x00, 0x00)),
)

#: Friendly names for the default (non-macro) button functions.
BUTTON_FUNCTION_NAMES: Final[dict[int, str]] = {
    0x81: "left click",
    0x82: "right click",
    0x83: "middle click",
    0x89: "button 6 function",
    0x8A: "button 5 function",
    0x99: "DPI function",
}

#: Tentative event categories (wire semantics are not fully confirmed yet).
EVENT_HINTS: Final[dict[int, str]] = {
    0: "delay?",
    1: "mouse button",
    2: "mouse move",
    3: "special",
    4: "wheel",
    5: "special",
    6: "keyboard",
    7: "special",
    8: "special",
    132: "mouse move",
}


# --------------------------------------------------------------------------- #
# Validation / addresses
# --------------------------------------------------------------------------- #
def validate_slot(slot: int) -> int:
    """Validate a 1-based macro slot index (1..20)."""
    if not isinstance(slot, int) or isinstance(slot, bool) or not 1 <= slot <= MACRO_SLOT_COUNT:
        raise ValueError(f"macro slot must be 1..{MACRO_SLOT_COUNT}, got {slot!r}")
    return slot


def validate_button(button: int) -> int:
    """Validate a 1-based physical button index (1..6)."""
    if not isinstance(button, int) or isinstance(button, bool) or not 1 <= button <= BUTTON_COUNT:
        raise ValueError(f"button must be 1..{BUTTON_COUNT}, got {button!r}")
    return button


def validate_loops(loops: int) -> int:
    """Validate the repeat count stored in a macro binding (1..255)."""
    if not isinstance(loops, int) or isinstance(loops, bool) or not 1 <= loops <= 0xFF:
        raise ValueError(f"loops must be 1..255, got {loops!r}")
    return loops


def macro_slot_address(slot: int) -> int:
    """Wire address of the 200-byte macro slot (1-based *slot*)."""
    return MACRO_ADDRESS_BASE + MACRO_RECORD_SIZE * (validate_slot(slot) - 1)


# --------------------------------------------------------------------------- #
# Events
# --------------------------------------------------------------------------- #
def _parse_byte(token: str) -> int:
    token = token.strip().lower()
    try:
        value = int(token, 16) if token.startswith("0x") else int(token, 10)
    except ValueError as exc:
        raise ValueError(f"invalid byte value: {token!r}") from exc
    if not 0 <= value <= 0xFF:
        raise ValueError(f"byte value must be 0..255, got {value}")
    return value


@dataclass(frozen=True, slots=True)
class MacroEvent:
    """One raw 3-byte macro event ``(map, data_lo, data_hi)``."""

    map: int
    data_lo: int
    data_hi: int

    def __post_init__(self) -> None:
        for name in ("map", "data_lo", "data_hi"):
            value = getattr(self, name)
            if not isinstance(value, int) or isinstance(value, bool) or not 0 <= value <= 0xFF:
                raise ValueError(f"{name} must be a byte (0..255), got {value!r}")

    @classmethod
    def from_bytes(cls, data: bytes) -> MacroEvent:
        data = bytes(data)
        if len(data) != 3:
            raise ValueError(f"macro event must be 3 bytes, got {len(data)}")
        return cls(data[0], data[1], data[2])

    @classmethod
    def parse(cls, text: str) -> MacroEvent:
        """Parse ``MAP:DATALO:DATAHI`` (decimal or ``0x`` hexadecimal)."""
        parts = text.replace(",", ":").split(":")
        if len(parts) != 3:
            raise ValueError(f"event must look like MAP:DATALO:DATAHI, got {text!r}")
        return cls(_parse_byte(parts[0]), _parse_byte(parts[1]), _parse_byte(parts[2]))

    def to_bytes(self) -> bytes:
        return bytes((self.map, self.data_lo, self.data_hi))

    @property
    def hex(self) -> str:
        return self.to_bytes().hex(" ")

    @property
    def hint(self) -> str | None:
        return EVENT_HINTS.get(self.map)

    def describe(self) -> str:
        base = f"{self.map}:{self.data_lo}:{self.data_hi}"
        return f"{base} ({self.hint})" if self.hint else base

    def to_dict(self) -> dict[str, Any]:
        return {
            "map": self.map,
            "data_lo": self.data_lo,
            "data_hi": self.data_hi,
            "hex": self.hex,
            "hint": self.hint,
        }


def _triples(data: bytes) -> list[bytes]:
    return [data[index : index + 3] for index in range(0, len(data) - 2, 3)]


def _has_explicit_map6(data: bytes) -> bool:
    """Whether the block uses raw mode (a Map-6 event other than the trailer)."""
    for triple in _triples(data):
        if triple == b"\xff\xff\xff" or triple == b"\x00\x00\x00":
            break
        if triple[0] == 6 and triple != MACRO_TRAILER:
            return True
    return False


def serialize_macro_events(events: Iterable[MacroEvent]) -> bytes:
    """Encode events into a 200-byte macro payload.

    The vendor tool groups events in chunks of four and appends ``06 01 00``
    after each chunk plus a final trailer. When any event uses Map 6
    (keyboard/delay), the events are copied as raw triples with no trailers.
    """
    items = tuple(events)
    if not items:
        out = bytearray(MACRO_PAYLOAD_SIZE)
        out[0:3] = MACRO_TRAILER
        return bytes(out)

    raw_mode = any(event.map == 6 for event in items)
    out = bytearray()
    if raw_mode:
        for event in items:
            out += event.to_bytes()
    else:
        for index, event in enumerate(items):
            out += event.to_bytes()
            if (index + 1) % 4 == 0:
                out += MACRO_TRAILER
        if len(items) % 4 != 0:
            out += MACRO_TRAILER
    if len(out) > MACRO_PAYLOAD_SIZE:
        raise ValueError(f"macro is too long: {len(out)} bytes, device slot holds {MACRO_PAYLOAD_SIZE} bytes")
    out += bytes(MACRO_PAYLOAD_SIZE - len(out))
    return bytes(out)


@dataclass(frozen=True, slots=True)
class MacroBlock:
    """The 200-byte macro payload of one slot."""

    events: tuple[MacroEvent, ...]
    raw: bytes = b""

    @classmethod
    def parse(cls, data: bytes) -> MacroBlock:
        data = bytes(data)
        if len(data) != MACRO_PAYLOAD_SIZE:
            raise ValueError(f"macro block must be {MACRO_PAYLOAD_SIZE} bytes, got {len(data)}")
        if all(byte == MACRO_UNPROGRAMMED for byte in data):
            return cls((), data)
        raw_mode = _has_explicit_map6(data)
        events: list[MacroEvent] = []
        for offset in range(0, len(data) - 2, 3):
            triple = data[offset : offset + 3]
            if triple == b"\xff\xff\xff" or triple == b"\x00\x00\x00":
                break
            if triple == MACRO_TRAILER and not raw_mode:
                continue
            events.append(MacroEvent(triple[0], triple[1], triple[2]))
        return cls(tuple(events), data)

    @classmethod
    def from_events(cls, events: Iterable[MacroEvent]) -> MacroBlock:
        items = tuple(events)
        return cls(items, serialize_macro_events(items))

    @classmethod
    def empty(cls) -> MacroBlock:
        return cls.from_events(())

    def to_bytes(self) -> bytes:
        return serialize_macro_events(self.events)

    @property
    def is_empty(self) -> bool:
        return not self.events

    @property
    def is_unprogrammed(self) -> bool:
        return len(self.raw) == MACRO_PAYLOAD_SIZE and all(byte == MACRO_UNPROGRAMMED for byte in self.raw)

    def to_dict(self) -> dict[str, Any]:
        return {
            "events": [event.to_dict() for event in self.events],
            "count": len(self.events),
            "empty": self.is_empty,
            "raw": self.raw.hex() if self.raw else self.to_bytes().hex(),
        }


# --------------------------------------------------------------------------- #
# Button maps / bindings
# --------------------------------------------------------------------------- #
@dataclass(frozen=True, slots=True)
class MacroBinding:
    """A confirmed macro binding: button entry ``91 <slot-1> <loops> 00``."""

    slot: int
    loops: int = 1

    def __post_init__(self) -> None:
        validate_slot(self.slot)
        validate_loops(self.loops)

    def to_bytes(self) -> bytes:
        return bytes((MACRO_MARKER, self.slot - 1, self.loops, 0x00))

    def to_dict(self) -> dict[str, Any]:
        return {"slot": self.slot, "loops": self.loops}


@dataclass(frozen=True, slots=True)
class ButtonBinding:
    """Decoded view of one 4-byte button-table entry."""

    button: int
    raw: bytes
    kind: str  # "macro" | "function" | "opaque"
    macro: MacroBinding | None = None
    function: int | None = None
    repeat_flag: int | None = None

    @classmethod
    def from_entry(cls, button: int, entry: bytes) -> ButtonBinding:
        validate_button(button)
        entry = bytes(entry)
        if len(entry) != 4:
            raise ValueError(f"button entry must be 4 bytes, got {len(entry)}")
        if entry[0] == MACRO_MARKER:
            if entry[1] in (MACRO_REPEAT_DOWN, MACRO_REPEAT_UNTIL) and entry[2:] == b"\xff\xff":
                return cls(button, entry, "opaque", repeat_flag=entry[1])
            if entry[1] < MACRO_SLOT_COUNT and entry[2] >= 1 and entry[3] == 0:
                return cls(button, entry, "macro", macro=MacroBinding(entry[1] + 1, entry[2]))
            return cls(button, entry, "opaque")
        return cls(button, entry, "function", function=entry[0])

    @property
    def slot(self) -> int | None:
        return self.macro.slot if self.macro is not None else None

    @property
    def loops(self) -> int | None:
        return self.macro.loops if self.macro is not None else None

    @property
    def label(self) -> str:
        if self.macro is not None:
            loops = "" if self.macro.loops == 1 else f", loops {self.macro.loops}"
            return f"macro slot {self.macro.slot}{loops}"
        if self.repeat_flag is not None:
            return f"macro (repeat flag 0x{self.repeat_flag:02X}, preserved)"
        if self.function is not None:
            name = BUTTON_FUNCTION_NAMES.get(self.function)
            if name:
                return name
            return f"function 0x{self.function:02X}"
        return f"raw {self.raw.hex(' ')}"

    def to_dict(self) -> dict[str, Any]:
        return {
            "button": self.button,
            "kind": self.kind,
            "raw": self.raw.hex(),
            "slot": self.slot,
            "loops": self.loops,
            "label": self.label,
        }


@dataclass(frozen=True, slots=True)
class ButtonMap:
    """The 175-byte button/function payload of one profile."""

    raw: bytes

    def __post_init__(self) -> None:
        if len(self.raw) != BUTTON_MAP_SIZE:
            raise ValueError(f"button map must be {BUTTON_MAP_SIZE} bytes, got {len(self.raw)}")

    @classmethod
    def parse(cls, data: bytes) -> ButtonMap:
        return cls(bytes(data))

    def to_bytes(self) -> bytes:
        return self.raw

    def entry(self, button: int) -> bytes:
        validate_button(button)
        offset = BUTTON_TABLE_OFFSET + 4 * (button - 1)
        return self.raw[offset : offset + 4]

    def binding_at(self, button: int) -> ButtonBinding:
        return ButtonBinding.from_entry(button, self.entry(button))

    @property
    def bindings(self) -> tuple[ButtonBinding, ...]:
        return tuple(self.binding_at(button) for button in range(1, BUTTON_COUNT + 1))

    def with_entry(self, button: int, entry: bytes) -> ButtonMap:
        validate_button(button)
        entry = bytes(entry)
        if len(entry) != 4:
            raise ValueError(f"button entry must be 4 bytes, got {len(entry)}")
        if button == 1 and entry[0] == 0x82:
            raise ValueError(
                "refusing to write 0x82 into the left-button entry: that value corrupted the "
                "left button on hardware (0x81 is the safe left-click function)"
            )
        data = bytearray(self.raw)
        offset = BUTTON_TABLE_OFFSET + 4 * (button - 1)
        data[offset : offset + 4] = entry
        return ButtonMap(bytes(data))

    def bind_button(self, button: int, slot: int, loops: int = 1) -> ButtonMap:
        """Return a copy with *button* bound to macro *slot* (1-based)."""
        return self.with_entry(button, MacroBinding(slot, loops).to_bytes())

    def unbind_button(self, button: int) -> ButtonMap:
        """Return a copy with *button* restored to its factory function."""
        validate_button(button)
        return self.with_entry(button, DEFAULT_BUTTON_ENTRIES[button - 1])

    def bound_slots(self) -> tuple[int, ...]:
        """Sorted macro slots (1-based) referenced by any button of this profile."""
        slots = {binding.slot for binding in self.bindings if binding.slot is not None}
        return tuple(sorted(slots))

    def to_dict(self) -> dict[str, Any]:
        return {
            "raw": self.raw.hex(),
            "bindings": [binding.to_dict() for binding in self.bindings],
        }


def used_macro_slots(maps: Iterable[ButtonMap]) -> tuple[int, ...]:
    """Sorted macro slots referenced by any profile map."""
    slots: set[int] = set()
    for button_map in maps:
        slots.update(button_map.bound_slots())
    return tuple(sorted(slots))


# --------------------------------------------------------------------------- #
# Vendor MSMACRO text files
# --------------------------------------------------------------------------- #
_MSMACRO_KEY = re.compile(r"^(Map|DataL|DataH)_(\d+)$")


def parse_msmacro(text: str) -> list[MacroEvent]:
    """Parse the ``Map_k`` / ``DataL_k`` / ``DataH_k`` lines of an MSMACRO file."""
    records: dict[int, dict[str, int]] = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith(("[", ";", "#")) or "=" not in line:
            continue
        key, _, value = line.partition("=")
        match = _MSMACRO_KEY.match(key.strip())
        if match is None:
            continue
        try:
            number = int(value.strip(), 0)
        except ValueError:
            continue
        if not 0 <= number <= 0xFF:
            continue
        records.setdefault(int(match.group(2)), {})[match.group(1)] = number
    events: list[MacroEvent] = []
    for index in sorted(records):
        fields = records[index]
        if "Map" not in fields:
            continue
        events.append(
            MacroEvent(
                fields["Map"],
                fields.get("DataL", 0),
                fields.get("DataH", 0),
            )
        )
    return events


def load_msmacro(path: Path | str) -> list[MacroEvent]:
    """Read an MSMACRO text file and return its events."""
    return parse_msmacro(Path(path).expanduser().read_text(encoding="utf-8", errors="replace"))


def format_msmacro(events: Iterable[MacroEvent], name: str = "macro") -> str:
    """Render events as a vendor-compatible MSMACRO text file."""
    items = tuple(events)
    lines = [
        "[Setting]",
        f"MacroFilePath={name}.MSMACRO",
        "DefaultDelay=10",
        "DelayType=0",
        "LoopType=0",
        "LoopTime=1",
        f"Count={len(items)}",
        "",
    ]
    for index, event in enumerate(items):
        lines.append(f"Map_{index}={event.map}")
        lines.append(f"DataL_{index}={event.data_lo}")
        lines.append(f"DataH_{index}={event.data_hi}")
    return "\n".join(lines) + "\n"


def maps_to_dict(maps: Mapping[int, ButtonMap]) -> dict[str, str]:
    return {str(profile): button_map.to_bytes().hex() for profile, button_map in maps.items()}
