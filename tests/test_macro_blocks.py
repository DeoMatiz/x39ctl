"""Unit tests for the semantic macro block helpers (no Qt, no hardware)."""

from __future__ import annotations

import pytest

from x39ctl.macro import MacroBlock, MacroEvent, serialize_macro_events
from x39ctl.macro_blocks import (
    HID_KEY_NAMES,
    KEY_DOWN_MAP,
    KEY_UP_MAP,
    MAX_DELAY_MS,
    MAX_MOVE_PX,
    MIN_MOVE_PX,
    MOUSE_BUTTON_NAMES,
    MOUSE_BUTTONS,
    MOUSE_DOWN_MAP,
    MOUSE_MOVE_MAP,
    MOUSE_UP_MAP,
    BlockInfo,
    block_titles,
    classify_event,
    delay_event,
    delay_units,
    event_kind,
    is_move_event,
    key_down_event,
    key_name,
    key_press_events,
    key_up_event,
    mouse_button_name,
    mouse_click_events,
    mouse_down_event,
    mouse_up_event,
    move_event,
    signed_byte,
    summarize_events,
    total_delay_ms,
)


# --------------------------------------------------------------------------- #
# Event builders
# --------------------------------------------------------------------------- #
def test_constant_maps_match_the_wire_format() -> None:
    assert (MOUSE_DOWN_MAP, MOUSE_UP_MAP, MOUSE_MOVE_MAP) == (129, 1, 2)
    assert (KEY_DOWN_MAP, KEY_UP_MAP) == (132, 4)
    assert (MIN_MOVE_PX, MAX_MOVE_PX) == (-128, 127)
    assert MAX_DELAY_MS == 0xFFFF * 10


@pytest.mark.parametrize(
    ("ms", "expected"),
    [
        (0, MacroEvent(6, 0, 0)),
        (1, MacroEvent(6, 1, 0)),
        (10, MacroEvent(6, 1, 0)),
        (250, MacroEvent(6, 25, 0)),
        (2560, MacroEvent(6, 0, 1)),
        (2570, MacroEvent(6, 1, 1)),
        (MAX_DELAY_MS, MacroEvent(6, 255, 255)),
    ],
)
def test_delay_event_encodes_10ms_units(ms: int, expected: MacroEvent) -> None:
    event = delay_event(ms)
    assert event == expected
    assert event.delay_ms == (expected.data_hi << 8 | expected.data_lo) * 10


def test_delay_event_rounds_to_nearest_10ms_without_collapsing_positive_delays() -> None:
    assert delay_event(124) == MacroEvent(6, 12, 0)
    assert delay_event(125) == MacroEvent(6, 13, 0)
    assert delay_event(5) == MacroEvent(6, 1, 0)
    assert delay_event(MAX_DELAY_MS + 5000) == MacroEvent(6, 255, 255)
    assert delay_units(0) == 0
    assert delay_units(123) == 12
    assert delay_units(MAX_DELAY_MS * 2) == 0xFFFF


@pytest.mark.parametrize("ms", [-1, -10, True, 1.5, "100", None])
def test_delay_event_rejects_bad_values(ms: object) -> None:
    with pytest.raises(ValueError):
        delay_event(ms)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        delay_units(ms)  # type: ignore[arg-type]


def test_mouse_button_events() -> None:
    assert mouse_down_event(1) == MacroEvent(129, 1, 0)
    assert mouse_up_event(4) == MacroEvent(1, 4, 0)
    assert mouse_click_events(2) == (MacroEvent(129, 2, 0), MacroEvent(1, 2, 0))
    assert mouse_click_events(8, 0) == (MacroEvent(129, 8, 0), MacroEvent(1, 8, 0))
    assert mouse_click_events(16, 50) == (
        MacroEvent(129, 16, 0),
        MacroEvent(6, 5, 0),
        MacroEvent(1, 16, 0),
    )
    assert [code for code, _name in MOUSE_BUTTONS] == [1, 4, 2, 8, 16]
    assert set(MOUSE_BUTTON_NAMES) == {1, 2, 4, 8, 16}


def test_keyboard_key_events() -> None:
    assert key_down_event(0x1B) == MacroEvent(132, 27, 0)
    assert key_up_event(0x1B) == MacroEvent(4, 27, 0)
    assert key_press_events(0x04) == (MacroEvent(132, 4, 0), MacroEvent(4, 4, 0))
    assert key_press_events(0x04, 20) == (
        MacroEvent(132, 4, 0),
        MacroEvent(6, 2, 0),
        MacroEvent(4, 4, 0),
    )


def test_move_event_uses_signed_bytes() -> None:
    assert move_event(127, -128) == MacroEvent(2, 127, 128)
    assert move_event(-1, 1) == MacroEvent(2, 255, 1)
    assert move_event(0, 0) == MacroEvent(2, 0, 0)
    assert signed_byte(0) == 0
    assert signed_byte(127) == 127
    assert signed_byte(128) == -128
    assert signed_byte(255) == -1


@pytest.mark.parametrize(("dx", "dy"), [(128, 0), (0, 128), (-129, 0), (0, -129), (True, 0), (0, 1.5)])
def test_move_event_rejects_out_of_range(dx: object, dy: object) -> None:
    with pytest.raises(ValueError):
        move_event(dx, dy)  # type: ignore[arg-type]


# --------------------------------------------------------------------------- #
# Names
# --------------------------------------------------------------------------- #
def test_button_and_key_names() -> None:
    assert mouse_button_name(1) == "Left"
    assert mouse_button_name(2) == "Right"
    assert mouse_button_name(4) == "Middle"
    assert mouse_button_name(8) == "Back"
    assert mouse_button_name(16) == "Forward"
    assert mouse_button_name(0x20) == "Button 0x20"

    assert key_name(0x04) == "A"
    assert key_name(0x1D) == "Z"
    assert key_name(0x1E) == "1"
    assert key_name(0x27) == "0"
    assert key_name(0x1B) == "X"
    assert key_name(0x28) == "Enter"
    assert key_name(0x2C) == "Space"
    assert key_name(0x3A) == "F1"
    assert key_name(0x45) == "F12"
    assert key_name(0xE0) == "Left Ctrl"
    assert key_name(0xE7) == "Right GUI"
    assert key_name(0xFF) == "Usage 0xFF"
    assert len(HID_KEY_NAMES) == len(set(HID_KEY_NAMES.values())) or "Menu" in HID_KEY_NAMES.values()
    assert HID_KEY_NAMES[0x1B] == "X"


# --------------------------------------------------------------------------- #
# Classification
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    ("event", "expected"),
    [
        (
            MacroEvent(6, 25, 0),
            BlockInfo("delay", "WAIT", "Delay 250 ms", "delay"),
        ),
        (
            MacroEvent(129, 1, 0),
            BlockInfo("mouse", "BTN", "Mouse Left button down", "mouse"),
        ),
        (
            MacroEvent(1, 4, 0),
            BlockInfo("mouse", "BTN", "Mouse Middle button up", "mouse"),
        ),
        (
            MacroEvent(2, 20, 0),
            BlockInfo("move", "MOVE", "Move mouse right 20 px", "move"),
        ),
        (
            MacroEvent(2, 236, 0),
            BlockInfo("move", "MOVE", "Move mouse left 20 px", "move"),
        ),
        (
            MacroEvent(2, 0, 20),
            BlockInfo("move", "MOVE", "Move mouse down 20 px", "move"),
        ),
        (
            MacroEvent(2, 0, 236),
            BlockInfo("move", "MOVE", "Move mouse up 20 px", "move"),
        ),
        (
            MacroEvent(2, 5, 251),
            BlockInfo("move", "MOVE", "Move mouse X +5, Y -5 px", "move"),
        ),
        (
            MacroEvent(2, 0, 0),
            BlockInfo("move", "MOVE", "Move mouse 0 px", "move"),
        ),
        (
            MacroEvent(132, 27, 0),
            BlockInfo("key", "KEY", "Key X down", "key"),
        ),
        (
            MacroEvent(4, 27, 0),
            BlockInfo("key", "KEY", "Key X up", "key"),
        ),
        (
            MacroEvent(132, 27, 1),
            BlockInfo("raw", "RAW", "Raw event \u00b7 map 132", "raw"),
        ),
        (
            MacroEvent(99, 0, 0),
            BlockInfo("raw", "RAW", "Raw event \u00b7 map 99", "raw"),
        ),
    ],
)
def test_classify_event(event: MacroEvent, expected: BlockInfo) -> None:
    assert classify_event(event) == expected


def test_summaries_and_totals() -> None:
    events = [
        mouse_down_event(1),
        mouse_up_event(1),
        delay_event(250),
        key_down_event(0x1B),
        key_up_event(0x1B),
    ]
    assert block_titles(events) == [
        "Mouse Left button down",
        "Mouse Left button up",
        "Delay 250 ms",
        "Key X down",
        "Key X up",
    ]
    assert event_kind(events[0]) == "mouse"
    assert event_kind(events[2]) == "delay"
    assert event_kind(events[3]) == "key"
    assert is_move_event(move_event(1, 2)) is True
    assert is_move_event(events[0]) is False
    assert total_delay_ms(events) == 250
    assert total_delay_ms([]) == 0
    assert summarize_events([]) == "Empty"
    assert summarize_events(events[:2]) == "Mouse Left button down \u2192 Mouse Left button up"
    assert (
        summarize_events(events, limit=3)
        == "Mouse Left button down \u2192 Mouse Left button up \u2192 Delay 250 ms \u2026 +2"
    )


# --------------------------------------------------------------------------- #
# Round trip with the real encoder
# --------------------------------------------------------------------------- #
def test_mixed_keyboard_mouse_move_and_delay_round_trip() -> None:
    events = [
        key_down_event(0x1B),
        key_up_event(0x1B),
        *mouse_click_events(1, 30),
        move_event(20, -10),
        delay_event(100),
    ]
    payload = serialize_macro_events(events)
    block = MacroBlock.parse(payload)
    assert list(block.events) == events
    # An explicit Map-6 delay switches the vendor writer to verbatim mode.
    assert payload[: len(events) * 3] == b"".join(event.to_bytes() for event in events)
    assert all(event.delay_ms is not None for event in events if event.map == 6)


def test_macro_without_explicit_delay_gets_vendor_defaults_on_serialize() -> None:
    events = [mouse_down_event(1), mouse_up_event(1), key_down_event(0x04), key_up_event(0x04)]
    payload = serialize_macro_events(events)
    triples = [MacroEvent.from_bytes(payload[i : i + 3]) for i in range(0, 18, 3)]
    assert triples == [*events, MacroEvent(6, 1, 0), MacroEvent(6, 1, 0)]
    # Parsing strips the automatic 10 ms delays again.
    assert list(MacroBlock.parse(payload).events) == events
