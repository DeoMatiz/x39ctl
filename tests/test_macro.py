"""Unit tests for the pure button-map / macro encodings."""

from __future__ import annotations

from pathlib import Path

import pytest

from conftest import default_map_payload
from x39ctl.macro import (
    BUTTON_MAP_SIZE,
    DEFAULT_BUTTON_ENTRIES,
    DEFAULT_EXTRA_ENTRIES,
    DEFAULT_MAIN_ENTRIES,
    DEFAULT_SIDE_ENTRIES,
    EXTRA_TABLE_OFFSET,
    MACRO_ADDRESS_BASE,
    MACRO_DEFAULT_DELAY,
    MACRO_DELAY_MAP,
    MACRO_PAYLOAD_SIZE,
    MACRO_SLOT_COUNT,
    MAIN_TABLE_OFFSET,
    SIDE_TABLE_OFFSET,
    ButtonBinding,
    ButtonMap,
    MacroBinding,
    MacroBlock,
    MacroEvent,
    format_msmacro,
    load_msmacro,
    macro_slot_address,
    maps_to_dict,
    parse_button,
    parse_msmacro,
    serialize_macro_events,
    used_macro_slots,
    validate_button,
    validate_loops,
    validate_slot,
)


def test_slot_addresses() -> None:
    assert macro_slot_address(1) == MACRO_ADDRESS_BASE
    assert macro_slot_address(2) == MACRO_ADDRESS_BASE + 0xC8
    assert macro_slot_address(MACRO_SLOT_COUNT) == 0x1350


@pytest.mark.parametrize("slot", [0, -1, 21, True, "1"])
def test_invalid_slots(slot: object) -> None:
    with pytest.raises(ValueError):
        validate_slot(slot)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "button", [0, 21, -2, True, "bogus", "s0", "s13", "m7", "e3", "main:0", "side:13", "extra:3"]
)
def test_invalid_buttons(button: object) -> None:
    with pytest.raises(ValueError):
        validate_button(button)  # type: ignore[arg-type]


def test_button_references_and_offsets() -> None:
    side5 = parse_button("s5")
    assert (side5.id, side5.group, side5.number, side5.offset) == (11, "side", 5, 106)
    assert side5.offset == SIDE_TABLE_OFFSET + 4 * 4
    assert (side5.name, side5.short) == ("side 5", "s5")
    assert parse_button("side:5") == side5
    assert parse_button("SIDE_5") == side5
    assert parse_button(11) == side5
    assert validate_button("s5") == 11

    main5 = parse_button("m5")
    assert (main5.id, main5.offset) == (5, 82)
    assert main5.offset == MAIN_TABLE_OFFSET + 4 * 4
    assert parse_button("main:5") == main5
    assert parse_button(5) == main5

    extra2 = parse_button("e2")
    assert (extra2.id, extra2.offset) == (20, 158)
    assert extra2.offset == EXTRA_TABLE_OFFSET + 4
    assert parse_button(19).offset == EXTRA_TABLE_OFFSET == 154
    assert parse_button("extra:1") == parse_button(19)

    assert main5.default_entry == DEFAULT_MAIN_ENTRIES[4] == bytes((0x8A, 0, 0, 0))
    assert side5.default_entry == DEFAULT_SIDE_ENTRIES[4] == bytes((0x90, 0, 0x22, 0))
    assert extra2.default_entry == DEFAULT_EXTRA_ENTRIES[1] == bytes((0x8C, 0, 0, 0))
    assert len(DEFAULT_BUTTON_ENTRIES) == 20


@pytest.mark.parametrize("loops", [0, 256, -1])
def test_invalid_loops(loops: int) -> None:
    with pytest.raises(ValueError):
        validate_loops(loops)


def test_event_parse_variants() -> None:
    assert MacroEvent.parse("1:1:0") == MacroEvent(1, 1, 0)
    assert MacroEvent.parse("0x84:0x28:0x00") == MacroEvent(132, 40, 0)
    assert MacroEvent.parse("132,40,0") == MacroEvent(132, 40, 0)
    assert MacroEvent.from_bytes(bytes((6, 2, 0))).hex == "06 02 00"


@pytest.mark.parametrize("text", ["1:2", "1:2:3:4", "300:0:0", "x:0:0", "1:-1:0"])
def test_event_parse_rejects_garbage(text: str) -> None:
    with pytest.raises(ValueError):
        MacroEvent.parse(text)


DELAY_10MS = MacroEvent(MACRO_DELAY_MAP, 1, 0)


def test_serialize_groups_of_four() -> None:
    events = [MacroEvent(1, index, 0) for index in range(5)]
    payload = serialize_macro_events(events)
    assert len(payload) == MACRO_PAYLOAD_SIZE
    assert payload[:12] == bytes((1, 0, 0, 1, 1, 0, 1, 2, 0, 1, 3, 0))
    assert payload[12:15] == MACRO_DEFAULT_DELAY
    assert payload[15:18] == bytes((1, 4, 0))
    assert payload[18:21] == MACRO_DEFAULT_DELAY
    parsed = MacroBlock.parse(payload)
    # The automatic 10 ms delays are recognised and hidden, and re-encoding is exact.
    assert parsed.events == tuple(events)
    assert parsed.to_bytes() == payload


def test_serialize_exact_multiple_of_four_has_two_delays() -> None:
    # Vendor capture: four wheel events followed by two 06 01 00 (10 ms) delays.
    events = [MacroEvent(4, 0x70, 0), MacroEvent(4, 0xB0, 0), MacroEvent(4, 0x50, 0), MacroEvent(4, 0x10, 0)]
    payload = serialize_macro_events(events)
    expected = bytes((4, 0x70, 0, 4, 0xB0, 0, 4, 0x50, 0, 4, 0x10, 0, 6, 1, 0, 6, 1, 0))
    assert payload[: len(expected)] == expected
    assert payload[len(expected) :] == bytes(MACRO_PAYLOAD_SIZE - len(expected))
    parsed = MacroBlock.parse(payload)
    assert parsed.events == tuple(events)
    assert parsed.to_bytes() == payload


def test_serialize_without_explicit_delay_gets_default_delay() -> None:
    events = [MacroEvent(1, 2, 0), MacroEvent(1, 2, 1)]
    payload = serialize_macro_events(events)
    expected = bytes((1, 2, 0, 1, 2, 1, 6, 1, 0))
    assert payload[: len(expected)] == expected
    assert payload[len(expected) :] == bytes(MACRO_PAYLOAD_SIZE - len(expected))
    parsed = MacroBlock.parse(payload)
    assert parsed.events == tuple(events)
    assert parsed.to_bytes() == payload


def test_factory_slot_with_auto_delays_round_trips() -> None:
    # Factory slot 3 from the live backup: 4 events, 10 ms, 1 event, 10 ms.
    raw = bytes.fromhex(
        "84 00 50 00 32 00 01 02 00 00 96 00 06 01 00 01 02 01 06 01 00"
    )
    payload = raw + bytes(MACRO_PAYLOAD_SIZE - len(raw))
    parsed = MacroBlock.parse(payload)
    assert [event.hex for event in parsed.events] == [
        "84 00 50",
        "00 32 00",
        "01 02 00",
        "00 96 00",
        "01 02 01",
    ]
    assert parsed.to_bytes() == payload


def test_empty_macro() -> None:
    block = MacroBlock.empty()
    payload = block.to_bytes()
    assert payload[:3] == MACRO_DEFAULT_DELAY
    assert payload[3:] == bytes(MACRO_PAYLOAD_SIZE - 3)
    assert block.is_empty
    assert not block.is_unprogrammed
    assert MacroBlock.parse(payload).events == ()
    assert MacroBlock.parse(payload).is_empty


def test_single_delay_slot_reads_as_empty() -> None:
    payload = MACRO_DEFAULT_DELAY + bytes(MACRO_PAYLOAD_SIZE - 3)
    block = MacroBlock.parse(payload)
    assert block.events == ()
    assert block.is_empty
    assert block.to_bytes() == payload


def test_mace_round_trips_verbatim() -> None:
    triples = [
        (129, 1, 0),
        (1, 1, 0),
        (129, 4, 0),
        (1, 4, 0),
        (129, 2, 0),
        (1, 2, 0),
        (129, 8, 0),
        (1, 8, 0),
        (129, 16, 0),
        (1, 16, 0),
        (2, 255, 0),
        (2, 2, 0),
        (2, 0, 255),
        (2, 0, 1),
        (6, 1, 0),
    ]
    events = [MacroEvent(*triple) for triple in triples]
    payload = serialize_macro_events(events)
    used = 3 * len(events)
    assert payload[:used] == b"".join(event.to_bytes() for event in events)
    assert payload[used:] == bytes(MACRO_PAYLOAD_SIZE - used)
    parsed = MacroBlock.parse(payload)
    assert parsed.events == tuple(events)
    assert parsed.events[-1] == MacroEvent(6, 1, 0)
    assert parsed.to_bytes() == payload


def test_trailing_delay_is_preserved_in_raw_mode() -> None:
    events = [MacroEvent(4, 0x04, 0), MacroEvent(6, 25, 0), MacroEvent(1, 1, 0), MacroEvent(1, 1, 1), MacroEvent(6, 1, 0)]
    payload = serialize_macro_events(events)
    parsed = MacroBlock.parse(payload)
    assert parsed.events == tuple(events)
    assert parsed.to_bytes() == payload


def test_delay_event_formula_and_hints() -> None:
    assert MacroEvent(6, 1, 0).delay_ms == 10
    assert MacroEvent(6, 250, 0).delay_ms == 2500
    assert MacroEvent(6, 0, 1).delay_ms == 2560
    assert MacroEvent(6, 1, 0).hint == "delay 10 ms"
    assert MacroEvent(4, 40, 0).delay_ms is None
    assert MacroEvent(4, 40, 0).hint == "keyboard key up"
    assert MacroEvent(132, 40, 0).hint == "keyboard key down"
    assert MacroEvent(1, 1, 0).hint == "mouse button up"
    assert MacroEvent(129, 1, 0).hint == "mouse button down"
    assert MacroEvent(2, 2, 0).hint == "mouse move"


def test_unprogrammed_slot() -> None:
    block = MacroBlock.parse(b"\xff" * MACRO_PAYLOAD_SIZE)
    assert block.events == ()
    assert block.is_unprogrammed
    assert block.is_empty


def test_padding_stops_parsing() -> None:
    payload = bytes((1, 1, 0)) + bytes(MACRO_PAYLOAD_SIZE - 3)
    assert MacroBlock.parse(payload).events == (MacroEvent(1, 1, 0),)


def test_raw_mode_keeps_map6_events() -> None:
    events = [MacroEvent(6, 250, 0), MacroEvent(4, 40, 0), MacroEvent(132, 40, 0)]
    payload = serialize_macro_events(events)
    assert payload[:9] == bytes((6, 250, 0, 4, 40, 0, 132, 40, 0))
    assert MacroBlock.parse(payload).events == tuple(events)


def test_too_long_macro() -> None:
    with pytest.raises(ValueError):
        serialize_macro_events([MacroEvent(1, index, 0) for index in range(70)])


def test_button_map_defaults() -> None:
    button_map = ButtonMap.parse(default_map_payload(1))
    labels = [binding.label for binding in button_map.bindings]
    assert labels == [
        "left click",
        "right click",
        "middle click",
        "DPI function",
        "factory function 0x8A",
        "factory function 0x89",
        "key 1",
        "key 2",
        "key 3",
        "key 4",
        "key 5",
        "key 6",
        "key 7",
        "key 8",
        "key 9",
        "key 0",
        "keypad +",
        "keypad -",
        "factory function 0x8B",
        "factory function 0x8C",
    ]
    assert [binding.button_name for binding in button_map.bindings[:7]] == [
        "main 1",
        "main 2",
        "main 3",
        "main 4",
        "main 5",
        "main 6",
        "side 1",
    ]
    assert all(binding.is_default for binding in button_map.bindings)
    assert button_map.bound_slots() == ()


def test_button_map_preserves_untouched_bytes() -> None:
    original = default_map_payload(2)
    button_map = ButtonMap.parse(original).bind_button(5, 7, loops=3)
    assert button_map.entry(5) == bytes((0x91, 6, 3, 0))
    offset = MAIN_TABLE_OFFSET + 4 * 4
    assert button_map.raw[:offset] == original[:offset]
    assert button_map.raw[offset + 4 :] == original[offset + 4 :]
    assert len(button_map.raw) == BUTTON_MAP_SIZE


def test_side_button_bind_only_touches_side_entry() -> None:
    original = default_map_payload(2)
    button_map = ButtonMap.parse(original).bind_button("s5", 7, loops=3)
    offset = SIDE_TABLE_OFFSET + 4 * 4
    assert offset == 106
    assert button_map.entry("s5") == bytes((0x91, 6, 3, 0))
    assert button_map.raw[:offset] == original[:offset]
    assert button_map.raw[offset + 4 :] == original[offset + 4 :]
    # The main entry 5 (offset 82, factory function 0x8A) stays untouched.
    assert button_map.entry("m5") == bytes((0x8A, 0, 0, 0))
    assert button_map.binding_at("side:5").slot == 7
    assert button_map.binding_at(11) == button_map.binding_at("s5")
    assert button_map.bound_slots() == (7,)
    assert [binding.short for binding in button_map.bindings if not binding.is_default] == ["s5"]


def test_extra_button_bind_only_touches_extra_entry() -> None:
    original = default_map_payload(0)
    button_map = ButtonMap.parse(original).bind_button("e1", 4)
    offset = EXTRA_TABLE_OFFSET
    assert offset == 154
    assert button_map.entry("extra:1") == bytes((0x91, 3, 1, 0))
    assert button_map.raw[:offset] == original[:offset]
    assert button_map.raw[offset + 4 :] == original[offset + 4 :]
    assert button_map.entry("e2") == bytes((0x8C, 0, 0, 0))


def test_button_map_unbind_restores_factory_entry() -> None:
    button_map = ButtonMap.parse(default_map_payload(0))
    bound = button_map.bind_button(2, 1)
    assert bound.binding_at(2).slot == 1
    restored = bound.unbind_button(2)
    assert restored.entry(2) == DEFAULT_MAIN_ENTRIES[1]
    assert restored.binding_at(2).kind == "function"

    side_bound = button_map.bind_button("s5", 3, loops=2)
    side_restored = side_bound.unbind_button("side:5")
    assert side_restored.entry("s5") == DEFAULT_SIDE_ENTRIES[4] == bytes((0x90, 0, 0x22, 0))
    assert side_restored.raw == button_map.raw

    extra_bound = button_map.bind_button("e2", 3)
    assert extra_bound.unbind_button(20).entry("e2") == DEFAULT_EXTRA_ENTRIES[1]
    assert extra_bound.unbind_button("e2").raw == button_map.raw


def test_left_button_never_gets_right_click_value() -> None:
    button_map = ButtonMap.parse(default_map_payload(1))
    with pytest.raises(ValueError):
        button_map.with_entry(1, bytes((0x82, 0, 0, 0)))
    with pytest.raises(ValueError):
        button_map.with_entry("main:1", bytes((0x82, 0, 0, 0)))
    # 0x82 is fine for other buttons (including side 1) and 0x81 for the left button.
    assert button_map.with_entry(2, bytes((0x82, 0, 0, 0))).entry(2)[0] == 0x82
    assert button_map.with_entry("s1", bytes((0x82, 0, 0, 0))).entry("s1")[0] == 0x82
    assert button_map.with_entry(1, bytes((0x81, 0, 0, 0))).entry(1)[0] == 0x81


def test_binding_decoding() -> None:
    binding = ButtonBinding.from_entry(1, bytes((0x91, 0x00, 0x01, 0x00)))
    assert binding.kind == "macro"
    assert (binding.slot, binding.loops) == (1, 1)
    assert binding.label == "macro slot 1"
    assert binding.button_name == "main 1"
    assert binding.to_dict()["button_short"] == "m1"

    binding = ButtonBinding.from_entry("s5", MacroBinding(20, 255).to_bytes())
    assert (binding.slot, binding.loops) == (20, 255)
    assert binding.button_name == "side 5"
    assert binding.to_dict()["button_short"] == "s5"
    assert "255" in binding.label

    for flag in (0x40, 0x80):
        opaque = ButtonBinding.from_entry(3, bytes((0x91, flag, 0xFF, 0xFF)))
        assert opaque.kind == "opaque"
        assert opaque.repeat_flag == flag
        assert opaque.macro is None
        assert "preserved" in opaque.label

    assert ButtonBinding.from_entry(4, bytes((0x82, 0, 0, 0))).label == "right click"
    assert ButtonBinding.from_entry(5, bytes((0x91, 0, 0, 0))).kind == "opaque"
    assert ButtonBinding.from_entry("s5", bytes((0x90, 0, 0x22, 0))).label == "key 5"
    assert ButtonBinding.from_entry("s11", bytes((0x90, 0, 0x57, 0))).label == "keypad +"


def test_used_macro_slots() -> None:
    maps = [
        ButtonMap.parse(default_map_payload(0)),
        ButtonMap.parse(default_map_payload(1)).bind_button(3, 4).bind_button("s5", 2),
        ButtonMap.parse(default_map_payload(2)).bind_button(6, 4),
    ]
    assert used_macro_slots(maps) == (2, 4)


def test_maps_to_dict() -> None:
    maps = {0: ButtonMap.parse(default_map_payload(0))}
    result = maps_to_dict(maps)
    assert list(result) == ["0"]
    assert bytes.fromhex(result["0"]) == default_map_payload(0)


MSMACRO = """[Setting]
MacroFilePath=combo1.MSMACRO
DefaultDelay=10
DelayType=0
LoopType=0
LoopTime=1
Count=4
Map_0=132
DataH_0=0
DataL_0=4
Map_1=132
DataH_1=2
DataL_1=4
Map_2=1
DataH_2=0
DataL_2=1
Map_3=1
DataH_3=1
DataL_3=1
"""


def test_parse_msmacro() -> None:
    events = parse_msmacro(MSMACRO)
    assert events == [
        MacroEvent(132, 4, 0),
        MacroEvent(132, 4, 2),
        MacroEvent(1, 1, 0),
        MacroEvent(1, 1, 1),
    ]


def test_msmacro_roundtrip(tmp_path: Path) -> None:
    events = parse_msmacro(MSMACRO)
    path = tmp_path / "combo.MSMACRO"
    path.write_text(format_msmacro(events, "combo"), encoding="utf-8")
    assert load_msmacro(path) == events


def test_msmacro_ignores_broken_lines() -> None:
    text = "[Setting]\nCount=x\nMap_0=1\nDataL_0=notanumber\nMap_1=300\n"
    assert parse_msmacro(text) == [MacroEvent(1, 0, 0)]
