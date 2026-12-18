from __future__ import annotations

import pytest

from x39ctl.colors import parse_color, rgb_to_hsv
from x39ctl.protocol import (
    DPI_BLOCK_SIZE,
    MODES,
    DpiBlock,
    build_led_record,
    decode_active_stage,
    dpi_to_encoded,
    dpi_to_raw,
    encode_active_stage,
    encoded_to_dpi,
    parse_led_record,
    raw_to_dpi,
    resolve_mode,
)


@pytest.mark.parametrize(
    ("dpi", "raw"),
    [
        (50, 1),
        (200, 4),
        (400, 8),
        (800, 16),
        (1000, 20),
        (16000, 320),
        (16100, 321),
        (20000, 360),
        (32000, 480),
    ],
)
def test_dpi_roundtrip(dpi: int, raw: int) -> None:
    assert dpi_to_raw(dpi) == raw
    assert raw_to_dpi(raw) == dpi
    assert encoded_to_dpi(dpi_to_encoded(dpi)) == dpi


@pytest.mark.parametrize("dpi", [0, 49, 51, 16050, 32100])
def test_invalid_dpi(dpi: int) -> None:
    with pytest.raises(ValueError):
        dpi_to_raw(dpi)


def test_high_bit_encoding() -> None:
    assert dpi_to_encoded(16100) == 0x80A1
    assert dpi_to_encoded(20000) == 0x80C8
    assert dpi_to_encoded(32000) == 0x8140
    assert encoded_to_dpi(0x80A1) == 16100
    assert encoded_to_dpi(0x0140) == 16000


def test_dpi_block_parse_and_serialise() -> None:
    raw = bytearray(DPI_BLOCK_SIZE)
    raw[0] = 1  # 0-based firmware index of stage 2
    for index in range(5):
        offset = 2 + 6 * index
        code = 10 * (index + 1)
        raw[offset] = 1
        raw[offset + 1] = code & 0xFF
        raw[offset + 2] = 0
        raw[offset + 3] = code & 0xFF
        raw[offset + 4] = 0
    block = DpiBlock.parse(bytes(raw))
    assert block.active_stage == 2
    assert [stage.x_dpi for stage in block.stages] == [500, 1000, 1500, 2000, 2500]
    assert block.stages[0].xy_linked
    assert block.to_bytes() == bytes(raw)


def test_dpi_block_invalid_length() -> None:
    with pytest.raises(ValueError):
        DpiBlock.parse(b"\x00" * 10)


@pytest.mark.parametrize(("wire", "stage"), [(0, 1), (1, 2), (3, 4), (4, 5)])
def test_active_stage_uses_zero_based_wire_value(wire: int, stage: int) -> None:
    assert encode_active_stage(stage) == wire
    assert decode_active_stage(wire) == stage
    raw = bytearray(DPI_BLOCK_SIZE)
    raw[0] = wire
    block = DpiBlock.parse(bytes(raw))
    assert block.active_stage == stage
    assert block.to_bytes()[0] == wire


def test_active_stage_rejects_out_of_range_wire_value() -> None:
    raw = bytearray(DPI_BLOCK_SIZE)
    raw[0] = 5  # would freeze the mouse if written back
    block = DpiBlock.parse(bytes(raw))
    assert block.active_stage is None
    assert decode_active_stage(5) is None


@pytest.mark.parametrize("stage", [0, 6, -1])
def test_encode_active_stage_validates_range(stage: int) -> None:
    with pytest.raises(ValueError):
        encode_active_stage(stage)


def test_led_modes_and_records() -> None:
    record = build_led_record("breathing", "#FF6600", brightness=7, speed=5)
    assert record == bytes([0xFF, 0x66, 0x00, 2, 2, 1, 5])
    state = parse_led_record(record, profile=0)
    assert state.mode == "breathing"
    assert state.color == (255, 102, 0)
    assert state.brightness == 7
    assert state.speed == 5


def test_static_ignores_brightness_like_the_vendor_tool() -> None:
    record = build_led_record("static", "white", brightness=1, speed=3)
    assert record[4] == 0
    assert parse_led_record(record).brightness == 9


def test_off_record() -> None:
    record = build_led_record("off", "red", brightness=5, speed=5)
    assert record[3:6] == bytes([0, 0, 0])
    assert parse_led_record(record).mode == "off"


@pytest.mark.parametrize(
    "value",
    ["breath", "breathing", 0, "0"],
)
def test_resolve_mode_aliases(value: str | int) -> None:
    key, definition = resolve_mode(value)
    assert key == 0
    assert definition.name == "breathing"


def test_unknown_mode() -> None:
    with pytest.raises(ValueError):
        resolve_mode("party")
    with pytest.raises(ValueError):
        resolve_mode(9)


def test_unknown_effect_pair_is_preserved() -> None:
    state = parse_led_record(bytes([1, 2, 3, 0x42, 4, 0x43, 5]))
    assert state.mode is None
    assert state.c1 == 0x42
    assert state.c2 == 0x43


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("#ff6600", (255, 102, 0)),
        ("f60", (255, 102, 0)),
        ("#F60", (255, 102, 0)),
        ("255,102,0", (255, 102, 0)),
        ("orange", (255, 128, 0)),
        ((1, 2, 3), (1, 2, 3)),
    ],
)
def test_parse_color(value: object, expected: tuple[int, int, int]) -> None:
    assert parse_color(value) == expected  # type: ignore[arg-type]


def test_parse_color_invalid() -> None:
    with pytest.raises(ValueError):
        parse_color("#GG0000")
    with pytest.raises(ValueError):
        parse_color((300, 0, 0))


def test_rgb_to_hsv() -> None:
    assert rgb_to_hsv((255, 0, 0))[0] == 0
    assert rgb_to_hsv((0, 255, 0))[0] == 120
    assert rgb_to_hsv((0, 0, 255))[0] == 240


def test_all_modes_build_and_parse() -> None:
    for key in MODES:
        record = build_led_record(key, "white", 5, 5)
        state = parse_led_record(record)
        assert state.mode == MODES[key].name
