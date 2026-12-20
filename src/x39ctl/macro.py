"""Pure helpers for button maps and hardware macros (Report ``0x04``).

Everything in this module is side-effect free so the encodings can be
unit-tested without a mouse. All multi-byte values on the wire are
little-endian.

Wire layout summary
-------------------
* A profile button map is a 175-byte (``0xAF``) payload stored at
  :data:`PROFILE_ADDRESSES`. It holds three groups of 4-byte button entries:
  the six main buttons at payload offset ``66 + 4 * (n - 1)``, the twelve side
  buttons at ``90 + 4 * (n - 1)`` and the two extra buttons at
  ``154 + 4 * (n - 1)``. Bytes outside those entries are preserved by
  read-modify-write.
* Buttons are addressed by a canonical ID ``1..20`` (main 1..6 = 1..6,
  side 1..12 = 7..18, extra 1..2 = 19..20) or by an explicit token such as
  ``"main:5"`` / ``"m5"``, ``"side:5"`` / ``"s5"`` or ``"extra:1"`` / ``"e1"``.
  See :func:`parse_button`.
* A macro slot is a 200-byte (``0xC8``) payload stored at
  :func:`macro_slot_address` (slots 1..20). It contains a sequence of 3-byte
  events ``(map, data_lo, data_hi)``. An unprogrammed slot reads back as 200
  ``0xFF`` bytes; an empty macro is stored as ``06 01 00`` followed by zeros.
  Map 6 is a delay: ``10 * ((data_hi << 8) | data_lo)`` milliseconds, so
  ``06 01 00`` is a 10 ms wait. The vendor tool inserts such a delay after
  every four events and at the end unless the macro already contains a Map-6
  delay; :meth:`MacroBlock.parse` recognises that exact chunked layout and
  hides only those automatic delays, keeping explicit ones (and raw payloads
  such as the ``mace`` macro) byte-exact.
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
MAIN_BUTTON_COUNT: Final = 6
SIDE_BUTTON_COUNT: Final = 12
EXTRA_BUTTON_COUNT: Final = 2
BUTTON_COUNT: Final = MAIN_BUTTON_COUNT + SIDE_BUTTON_COUNT + EXTRA_BUTTON_COUNT

MAIN_TABLE_OFFSET: Final = 66
SIDE_TABLE_OFFSET: Final = 90
EXTRA_TABLE_OFFSET: Final = 154
#: Backwards-compatible alias for the start of the main-button table.
BUTTON_TABLE_OFFSET: Final = MAIN_TABLE_OFFSET

MACRO_MARKER: Final = 0x91
MACRO_REPEAT_DOWN: Final = 0x40
MACRO_REPEAT_UNTIL: Final = 0x80
MACRO_UNPROGRAMMED: Final = 0xFF

#: Map-6 event meaning "wait": delay in ms is ``10 * ((data_hi << 8) | data_lo)``.
MACRO_DELAY_MAP: Final = 6

#: 10 ms delay event. The vendor tool inserts it after every four events and at the end
#: of a macro that has no explicit delay; an empty macro is this event followed by zeros.
MACRO_DEFAULT_DELAY: Final = bytes((MACRO_DELAY_MAP, 0x01, 0x00))

#: Factory entries of the six main buttons (seen on profiles 1..4).
DEFAULT_MAIN_ENTRIES: Final[tuple[bytes, ...]] = (
    bytes((0x81, 0x00, 0x00, 0x00)),
    bytes((0x82, 0x00, 0x00, 0x00)),
    bytes((0x83, 0x00, 0x00, 0x00)),
    bytes((0x99, 0x81, 0x03, 0x0A)),
    bytes((0x8A, 0x00, 0x00, 0x00)),
    bytes((0x89, 0x00, 0x00, 0x00)),
)

#: Keyboard usages the twelve side buttons emit at the factory: numeric 1..9,
#: 0, then keypad + and keypad -.
DEFAULT_SIDE_USAGES: Final[tuple[int, ...]] = (
    0x1E,
    0x1F,
    0x20,
    0x21,
    0x22,
    0x23,
    0x24,
    0x25,
    0x26,
    0x27,
    0x57,
    0x56,
)
DEFAULT_SIDE_ENTRIES: Final[tuple[bytes, ...]] = tuple(
    bytes((0x90, 0x00, usage, 0x00)) for usage in DEFAULT_SIDE_USAGES
)

#: Factory entries of the two extra buttons (profile button indices 40/41).
DEFAULT_EXTRA_ENTRIES: Final[tuple[bytes, ...]] = (
    bytes((0x8B, 0x00, 0x00, 0x00)),
    bytes((0x8C, 0x00, 0x00, 0x00)),
)

#: Factory entries indexed by canonical button ID - 1 (main, side, extra).
DEFAULT_BUTTON_ENTRIES: Final[tuple[bytes, ...]] = (
    DEFAULT_MAIN_ENTRIES + DEFAULT_SIDE_ENTRIES + DEFAULT_EXTRA_ENTRIES
)

#: Friendly names for keyboard usages emitted by single-key entries (``90 00 u 00``).
SINGLE_KEY_USAGE_NAMES: Final[dict[int, str]] = {
    **{0x1E + index: str((index + 1) % 10) for index in range(10)},
    0x57: "keypad +",
    0x56: "keypad -",
}

#: Friendly names for the default (non-macro) button functions.
BUTTON_FUNCTION_NAMES: Final[dict[int, str]] = {
    0x81: "left click",
    0x82: "right click",
    0x83: "middle click",
    0x99: "DPI function",
    0x8A: "factory function 0x8A",
    0x89: "factory function 0x89",
    0x8B: "factory function 0x8B",
    0x8C: "factory function 0x8C",
    0x8D: "factory function 0x8D",
}

#: Event categories recovered from the vendor macro editor.
EVENT_HINTS: Final[dict[int, str]] = {
    1: "mouse button up",
    2: "mouse move",
    4: "keyboard key up",
    6: "delay",
    129: "mouse button down",
    130: "mouse move",
    132: "keyboard key down",
}


# --------------------------------------------------------------------------- #
# Validation / addresses
# --------------------------------------------------------------------------- #
@dataclass(frozen=True, slots=True)
class ButtonRef:
    """Resolved physical button: canonical ID, group, number and map offset."""

    id: int
    group: str
    number: int
    offset: int

    @property
    def name(self) -> str:
        """Human-readable name, e.g. ``"side 5"``."""
        return f"{self.group} {self.number}"

    @property
    def short(self) -> str:
        """Compact token, e.g. ``"s5"``."""
        return f"{self.group[0]}{self.number}"

    @property
    def default_entry(self) -> bytes:
        return DEFAULT_BUTTON_ENTRIES[self.id - 1]

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "group": self.group,
            "number": self.number,
            "name": self.name,
            "offset": self.offset,
        }


#: Accepted by every button-taking API: canonical ID (1..20), token string or
#: an already resolved :class:`ButtonRef`.
ButtonLike = int | str | ButtonRef

_BUTTON_ERROR: Final = (
    "button must be main 1..6 (m1..m6), side 1..12 (s1..s12), extra 1..2 (e1..e2), "
    "or a canonical ID 1..20, got {button}"
)
_BUTTON_TOKEN = re.compile(r"(main|m|side|s|extra|e)[\s:_-]*(\d+)")


def _resolve_button_id(button_id: int) -> ButtonRef:
    if not 1 <= button_id <= BUTTON_COUNT:
        raise ValueError(_BUTTON_ERROR.format(button=repr(button_id)))
    if button_id <= MAIN_BUTTON_COUNT:
        number = button_id
        group, offset = "main", MAIN_TABLE_OFFSET + 4 * (number - 1)
    elif button_id <= MAIN_BUTTON_COUNT + SIDE_BUTTON_COUNT:
        number = button_id - MAIN_BUTTON_COUNT
        group, offset = "side", SIDE_TABLE_OFFSET + 4 * (number - 1)
    else:
        number = button_id - MAIN_BUTTON_COUNT - SIDE_BUTTON_COUNT
        group, offset = "extra", EXTRA_TABLE_OFFSET + 4 * (number - 1)
    return ButtonRef(button_id, group, number, offset)


def parse_button(button: ButtonLike) -> ButtonRef:
    """Resolve a button given as canonical ID (1..20) or as a group token.

    Canonical IDs are ``1..6`` = main 1..6, ``7..18`` = side 1..12 and
    ``19..20`` = extra 1..2. Tokens are ``main:N`` / ``mN``, ``side:N`` /
    ``sN`` and ``extra:N`` / ``eN`` (case-insensitive, optional separator).
    """
    if isinstance(button, ButtonRef):
        return _resolve_button_id(button.id)
    if isinstance(button, bool):
        raise ValueError(_BUTTON_ERROR.format(button=repr(button)))
    if isinstance(button, int):
        return _resolve_button_id(button)
    if isinstance(button, str):
        text = button.strip().lower()
        if text.isdigit():
            return _resolve_button_id(int(text))
        match = _BUTTON_TOKEN.fullmatch(text)
        if match is not None:
            prefix = match.group(1)[0]
            number = int(match.group(2))
            if prefix == "m":
                return _resolve_group("main", number, MAIN_BUTTON_COUNT, 0)
            if prefix == "s":
                return _resolve_group("side", number, SIDE_BUTTON_COUNT, MAIN_BUTTON_COUNT)
            return _resolve_group("extra", number, EXTRA_BUTTON_COUNT, MAIN_BUTTON_COUNT + SIDE_BUTTON_COUNT)
    raise ValueError(_BUTTON_ERROR.format(button=repr(button)))


def _resolve_group(group: str, number: int, count: int, id_base: int) -> ButtonRef:
    if not 1 <= number <= count:
        raise ValueError(_BUTTON_ERROR.format(button=f"{group}:{number}"))
    return _resolve_button_id(id_base + number)


def validate_button(button: ButtonLike) -> int:
    """Validate a physical button and return its canonical ID (1..20)."""
    return parse_button(button).id


def validate_slot(slot: int) -> int:
    """Validate a 1-based macro slot index (1..20)."""
    if not isinstance(slot, int) or isinstance(slot, bool) or not 1 <= slot <= MACRO_SLOT_COUNT:
        raise ValueError(f"macro slot must be 1..{MACRO_SLOT_COUNT}, got {slot!r}")
    return slot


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
    def delay_ms(self) -> int | None:
        """Delay in milliseconds for a Map-6 event, otherwise ``None``."""
        if self.map != MACRO_DELAY_MAP:
            return None
        return 10 * ((self.data_hi << 8) | self.data_lo)

    @property
    def hint(self) -> str | None:
        if self.delay_ms is not None:
            return f"delay {self.delay_ms} ms"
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


def serialize_macro_events(events: Iterable[MacroEvent]) -> bytes:
    """Encode events into a 200-byte macro payload.

    This mirrors the vendor macro writer. If any event uses Map 6 (a delay,
    including the default 10 ms ``06 01 00``), every event is copied verbatim
    and nothing is inserted. Otherwise the vendor tool appends the 10 ms delay
    ``06 01 00`` after every four events and once more at the end; a macro
    whose length is a multiple of four therefore ends with two of them
    (verified against the vendor capture: four wheel events followed by
    ``06 01 00 06 01 00``).
    """
    items = tuple(events)
    if not items:
        out = bytearray(MACRO_PAYLOAD_SIZE)
        out[0:3] = MACRO_DEFAULT_DELAY
        return bytes(out)

    raw_mode = any(event.map == MACRO_DELAY_MAP for event in items)
    out = bytearray()
    if raw_mode:
        for event in items:
            out += event.to_bytes()
    else:
        for index, event in enumerate(items):
            out += event.to_bytes()
            if (index + 1) % 4 == 0:
                out += MACRO_DEFAULT_DELAY
        out += MACRO_DEFAULT_DELAY
    if len(out) > MACRO_PAYLOAD_SIZE:
        raise ValueError(f"macro is too long: {len(out)} bytes, device slot holds {MACRO_PAYLOAD_SIZE} bytes")
    out += bytes(MACRO_PAYLOAD_SIZE - len(out))
    return bytes(out)


def _strip_auto_delays(triples: list[bytes]) -> list[bytes] | None:
    """Return *triples* without the vendor's automatic 10 ms delays, if any.

    ``None`` means the payload does not follow the vendor's chunked layout (it
    is raw mode, or simply unusual), so every triple must be kept verbatim.
    The layout checked here is exactly what :func:`serialize_macro_events`
    produces when no event uses Map 6: a ``06 01 00`` after every four events,
    the last group included, plus a final ``06 01 00``.
    """
    out: list[bytes] = []
    pos = 0
    total = len(triples)
    while pos < total:
        triple = triples[pos]
        if triple == MACRO_DEFAULT_DELAY:
            # A trailing delay after a partial group is the vendor's final one.
            if pos == total - 1 and out and len(out) % 4 != 0:
                return out
            return None
        if triple[0] == MACRO_DELAY_MAP:
            return None
        out.append(triple)
        pos += 1
        if len(out) % 4 == 0:
            if pos >= total or triples[pos] != MACRO_DEFAULT_DELAY:
                return None
            pos += 1
            if pos == total:
                return None
            if pos == total - 1 and triples[pos] == MACRO_DEFAULT_DELAY:
                return out
    return None


@dataclass(frozen=True, slots=True)
class MacroBlock:
    """The 200-byte macro payload of one slot."""

    events: tuple[MacroEvent, ...]
    raw: bytes = b""

    @classmethod
    def parse(cls, data: bytes) -> MacroBlock:
        """Decode the stored events.

        Every Map-6 delay is kept as a real event, except the delays that the
        vendor's chunked layout inserts automatically after every four events
        and at the end (those are stripped so ``parse(to_bytes(events))``
        returns *events* unchanged). A macro that contains any other Map-6
        delay — for example a user macro ending with an explicit 10 ms pause —
        is raw mode: all triples are kept verbatim and re-serialize
        byte-identically. The vendor's empty macro (a lone 10 ms delay followed
        by zeros) is reported as no events.
        """
        data = bytes(data)
        if len(data) != MACRO_PAYLOAD_SIZE:
            raise ValueError(f"macro block must be {MACRO_PAYLOAD_SIZE} bytes, got {len(data)}")
        if all(byte == MACRO_UNPROGRAMMED for byte in data):
            return cls((), data)
        triples: list[bytes] = []
        for offset in range(0, len(data) - 2, 3):
            triple = data[offset : offset + 3]
            if triple == b"\xff\xff\xff" or triple == b"\x00\x00\x00":
                break
            triples.append(triple)
        if triples == [MACRO_DEFAULT_DELAY]:
            return cls((), data)
        kept = _strip_auto_delays(triples)
        chosen = triples if kept is None else kept
        return cls(tuple(MacroEvent(triple[0], triple[1], triple[2]) for triple in chosen), data)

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
    def from_entry(cls, button: ButtonLike, entry: bytes) -> ButtonBinding:
        ref = parse_button(button)
        entry = bytes(entry)
        if len(entry) != 4:
            raise ValueError(f"button entry must be 4 bytes, got {len(entry)}")
        if entry[0] == MACRO_MARKER:
            if entry[1] in (MACRO_REPEAT_DOWN, MACRO_REPEAT_UNTIL) and entry[2:] == b"\xff\xff":
                return cls(ref.id, entry, "opaque", repeat_flag=entry[1])
            if entry[1] < MACRO_SLOT_COUNT and entry[2] >= 1 and entry[3] == 0:
                return cls(ref.id, entry, "macro", macro=MacroBinding(entry[1] + 1, entry[2]))
            return cls(ref.id, entry, "opaque")
        return cls(ref.id, entry, "function", function=entry[0])

    @property
    def ref(self) -> ButtonRef:
        """Resolved physical button (group, number, map offset)."""
        return _resolve_button_id(self.button)

    @property
    def button_name(self) -> str:
        """Human-readable button name, e.g. ``"side 5"``."""
        return self.ref.name

    @property
    def short(self) -> str:
        """Compact button token, e.g. ``"s5"``."""
        return self.ref.short

    @property
    def slot(self) -> int | None:
        return self.macro.slot if self.macro is not None else None

    @property
    def loops(self) -> int | None:
        return self.macro.loops if self.macro is not None else None

    @property
    def is_default(self) -> bool:
        """Whether the entry still equals the factory entry for this button."""
        return self.raw == self.ref.default_entry

    @property
    def label(self) -> str:
        if self.macro is not None:
            loops = "" if self.macro.loops == 1 else f", loops {self.macro.loops}"
            return f"macro slot {self.macro.slot}{loops}"
        if self.repeat_flag is not None:
            return f"macro (repeat flag 0x{self.repeat_flag:02X}, preserved)"
        if self.function is not None:
            if self.function == 0x90 and self.raw[1] == 0 and self.raw[3] == 0:
                usage = self.raw[2]
                name = SINGLE_KEY_USAGE_NAMES.get(usage)
                if name is not None:
                    return f"key {name}" if name.isdigit() else name
                return f"single key usage 0x{usage:02X}"
            name = BUTTON_FUNCTION_NAMES.get(self.function)
            if name:
                return name
            return f"function 0x{self.function:02X}"
        return f"raw {self.raw.hex(' ')}"

    def to_dict(self) -> dict[str, Any]:
        ref = self.ref
        return {
            "button": self.button,
            "button_name": ref.name,
            "button_short": ref.short,
            "kind": self.kind,
            "raw": self.raw.hex(),
            "slot": self.slot,
            "loops": self.loops,
            "label": self.label,
            "default": self.is_default,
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

    def entry(self, button: ButtonLike) -> bytes:
        ref = parse_button(button)
        return self.raw[ref.offset : ref.offset + 4]

    def binding_at(self, button: ButtonLike) -> ButtonBinding:
        ref = parse_button(button)
        return ButtonBinding.from_entry(ref.id, self.entry(ref))

    @property
    def bindings(self) -> tuple[ButtonBinding, ...]:
        return tuple(self.binding_at(button) for button in range(1, BUTTON_COUNT + 1))

    def with_entry(self, button: ButtonLike, entry: bytes) -> ButtonMap:
        ref = parse_button(button)
        entry = bytes(entry)
        if len(entry) != 4:
            raise ValueError(f"button entry must be 4 bytes, got {len(entry)}")
        if ref.id == 1 and entry[0] == 0x82:
            raise ValueError(
                "refusing to write 0x82 into the left-button entry: that value corrupted the "
                "left button on hardware (0x81 is the safe left-click function)"
            )
        data = bytearray(self.raw)
        data[ref.offset : ref.offset + 4] = entry
        return ButtonMap(bytes(data))

    def bind_button(self, button: ButtonLike, slot: int, loops: int = 1) -> ButtonMap:
        """Return a copy with *button* bound to macro *slot* (1-based)."""
        return self.with_entry(button, MacroBinding(slot, loops).to_bytes())

    def unbind_button(self, button: ButtonLike) -> ButtonMap:
        """Return a copy with *button* restored to its factory function."""
        ref = parse_button(button)
        return self.with_entry(ref, ref.default_entry)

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
