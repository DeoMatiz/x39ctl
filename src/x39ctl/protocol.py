"""Pure protocol helpers: constants, DPI encoding and LED records.

This module has no HID side effects, which makes it easy to unit-test.
All multi-byte values on the wire are little-endian.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

from .colors import RGB, parse_color

# --------------------------------------------------------------------------- #
# Device / interface
# --------------------------------------------------------------------------- #
VENDOR_ID: Final = 0x36B7
PRODUCT_ID: Final = 0xFD13
USAGE_PAGE: Final = 0xFFA0
USAGE: Final = 1

PROFILE_COUNT: Final = 5
DPI_STAGE_COUNT: Final = 5
DPI_BLOCK_SIZE: Final = 0x20
DPI_RECORD_SIZE: Final = 6
DPI_RECORD_OFFSET: Final = 2
LED_RECORD_SIZE: Final = 7

PROFILE_ADDRESSES: Final[tuple[int, ...]] = (0x40, 0x100, 0x1B0, 0x260, 0x310)
LED_ADDRESS_BASE: Final = 0x0449
LED_ADDRESS_STRIDE: Final = 8

# --------------------------------------------------------------------------- #
# DPI scale (device family 0xD3D)
# --------------------------------------------------------------------------- #
DPI_MIN: Final = 50
DPI_MAX: Final = 32000
DPI_FINE_MAX: Final = 16000
RAW_FINE_MAX: Final = 0x140
HIGH_BIT: Final = 0x8000
HIGH_BIT_BIAS: Final = 0xA0


def validate_profile(profile: int) -> int:
    """Validate a 0-based profile index."""
    if not isinstance(profile, int) or not 0 <= profile < PROFILE_COUNT:
        raise ValueError(f"profile must be 0..{PROFILE_COUNT - 1}, got {profile!r}")
    return profile


def validate_stage(stage: int) -> int:
    """Validate a 1-based DPI stage index."""
    if not isinstance(stage, int) or not 1 <= stage <= DPI_STAGE_COUNT:
        raise ValueError(f"DPI stage must be 1..{DPI_STAGE_COUNT}, got {stage!r}")
    return stage


def dpi_block_address(profile: int) -> int:
    """Address of the 32-byte DPI block for *profile*."""
    return PROFILE_ADDRESSES[validate_profile(profile)] + 2


def dpi_stage_address(profile: int, stage: int) -> int:
    """Address of the 5-byte record that holds *stage* of *profile*."""
    validate_stage(stage)
    return dpi_block_address(profile) + DPI_RECORD_OFFSET + DPI_RECORD_SIZE * (stage - 1)


def encode_active_stage(stage: int) -> int:
    """Convert a 1-based API stage number to the 0-based value on the wire.

    The firmware stores the selected stage as ``0..4``. Writing ``5`` makes
    the mouse stop responding until it is re-plugged, so this boundary is
    important.
    """
    return validate_stage(stage) - 1


def decode_active_stage(value: int) -> int | None:
    """Convert the 0-based firmware byte to a 1-based API stage number."""
    value = int(value)
    return value + 1 if 0 <= value < DPI_STAGE_COUNT else None


def led_address(profile: int) -> int:
    """Address of the 7-byte LED record for *profile*."""
    return LED_ADDRESS_BASE + LED_ADDRESS_STRIDE * validate_profile(profile)


def dpi_to_raw(dpi: int) -> int:
    """Convert DPI to the device's raw code.

    Codes ``0..320`` map to ``50..16000`` DPI in steps of 50.
    Codes above ``320`` map to ``16100..32000`` DPI in steps of 100.
    """
    dpi = int(dpi)
    if not DPI_MIN <= dpi <= DPI_MAX:
        raise ValueError(f"DPI must be in {DPI_MIN}..{DPI_MAX}, got {dpi}")
    if dpi <= DPI_FINE_MAX:
        if dpi % 50:
            raise ValueError(f"DPI up to {DPI_FINE_MAX} must be a multiple of 50, got {dpi}")
        return dpi // 50
    if dpi % 100:
        raise ValueError(f"DPI above {DPI_FINE_MAX} must be a multiple of 100, got {dpi}")
    return RAW_FINE_MAX + (dpi - DPI_FINE_MAX) // 100


def raw_to_dpi(code: int) -> int:
    """Convert a raw DPI code back to DPI."""
    code = int(code)
    if code < 0:
        raise ValueError(f"raw DPI code must be >= 0, got {code}")
    if code <= RAW_FINE_MAX:
        return code * 50
    return DPI_FINE_MAX + (code - RAW_FINE_MAX) * 100


def encode_raw(code: int) -> int:
    """Encode a raw code for the 16-bit register value."""
    code = int(code)
    if code < 0:
        raise ValueError(f"raw DPI code must be >= 0, got {code}")
    if code <= RAW_FINE_MAX:
        return code
    offset = code - HIGH_BIT_BIAS
    if not 0 <= offset <= 0x7FFF:
        raise ValueError(f"raw DPI code {code} is not encodable")
    return HIGH_BIT | offset


def decode_encoded(value: int) -> int:
    """Decode a 16-bit register value into a raw DPI code."""
    value = int(value) & 0xFFFF
    if value & HIGH_BIT:
        return (value & 0x7FFF) + HIGH_BIT_BIAS
    return value


def dpi_to_encoded(dpi: int) -> int:
    """Convert DPI directly to the 16-bit register value."""
    return encode_raw(dpi_to_raw(dpi))


def encoded_to_dpi(value: int) -> int:
    """Convert a 16-bit register value directly to DPI."""
    return raw_to_dpi(decode_encoded(value))


# --------------------------------------------------------------------------- #
# DPI block
# --------------------------------------------------------------------------- #
@dataclass(frozen=True, slots=True)
class DpiStage:
    """One DPI stage as stored on the device."""

    stage: int
    x_dpi: int
    y_dpi: int
    link: int
    x_raw: int
    y_raw: int
    pad: int = 0

    @property
    def xy_linked(self) -> bool:
        """Whether X and Y use the same DPI value."""
        return self.x_dpi == self.y_dpi

    def to_dict(self) -> dict[str, int | bool]:
        return {
            "stage": self.stage,
            "x_dpi": self.x_dpi,
            "y_dpi": self.y_dpi,
            "link": self.link,
            "x_raw": self.x_raw,
            "y_raw": self.y_raw,
            "xy_linked": self.xy_linked,
        }


@dataclass(frozen=True, slots=True)
class DpiBlock:
    """The 32-byte DPI block of a profile."""

    active_stage: int | None
    stages: tuple[DpiStage, ...]
    raw: bytes

    @classmethod
    def parse(cls, data: bytes) -> DpiBlock:
        data = bytes(data)
        if len(data) != DPI_BLOCK_SIZE:
            raise ValueError(f"DPI block must be {DPI_BLOCK_SIZE} bytes, got {len(data)}")
        active = data[0]
        stages: list[DpiStage] = []
        for index in range(DPI_STAGE_COUNT):
            offset = DPI_RECORD_OFFSET + DPI_RECORD_SIZE * index
            x_raw = data[offset + 1] | (data[offset + 2] << 8)
            y_raw = data[offset + 3] | (data[offset + 4] << 8)
            stages.append(
                DpiStage(
                    stage=index + 1,
                    x_dpi=raw_to_dpi(decode_encoded(x_raw)),
                    y_dpi=raw_to_dpi(decode_encoded(y_raw)),
                    link=data[offset],
                    x_raw=x_raw,
                    y_raw=y_raw,
                    pad=data[offset + 5],
                )
            )
        return cls(
            active_stage=decode_active_stage(active),
            stages=tuple(stages),
            raw=data,
        )

    def to_bytes(self) -> bytes:
        """Serialise the block back to its 32-byte representation."""
        data = bytearray(DPI_BLOCK_SIZE)
        data[0] = encode_active_stage(self.active_stage) if self.active_stage is not None else 0
        data[1] = self.raw[1] if len(self.raw) == DPI_BLOCK_SIZE else 0
        for index, stage in enumerate(self.stages):
            offset = DPI_RECORD_OFFSET + DPI_RECORD_SIZE * index
            data[offset] = stage.link & 0xFF
            data[offset + 1] = stage.x_raw & 0xFF
            data[offset + 2] = (stage.x_raw >> 8) & 0xFF
            data[offset + 3] = stage.y_raw & 0xFF
            data[offset + 4] = (stage.y_raw >> 8) & 0xFF
            data[offset + 5] = stage.pad & 0xFF
        return bytes(data)

    def to_dict(self) -> dict[str, object]:
        return {
            "active_stage": self.active_stage,
            "stages": [stage.to_dict() for stage in self.stages],
            "raw": self.raw.hex(),
        }


# --------------------------------------------------------------------------- #
# LED
# --------------------------------------------------------------------------- #
@dataclass(frozen=True, slots=True)
class LedMode:
    """Definition of an LED effect."""

    key: int | str
    name: str
    c1: int
    c2: int
    uses_color: bool
    uses_brightness: bool
    uses_speed: bool


#: Effects exposed by the official UI for the X-39 PRO.
MODES: Final[dict[int, LedMode]] = {
    0: LedMode(0, "breathing", 2, 1, uses_color=True, uses_brightness=True, uses_speed=True),
    1: LedMode(1, "rainbow", 3, 1, uses_color=False, uses_brightness=True, uses_speed=True),
    2: LedMode(2, "static", 1, 1, uses_color=True, uses_brightness=False, uses_speed=False),
    3: LedMode(3, "mode3", 5, 1, uses_color=True, uses_brightness=True, uses_speed=True),
    4: LedMode(4, "mode4", 6, 0, uses_color=True, uses_brightness=True, uses_speed=True),
    5: LedMode(5, "mode5", 7, 0, uses_color=True, uses_brightness=True, uses_speed=True),
    6: LedMode(6, "flash", 4, 1, uses_color=True, uses_brightness=True, uses_speed=True),
    7: LedMode(7, "off", 0, 0, uses_color=False, uses_brightness=False, uses_speed=False),
    8: LedMode(8, "mode8", 2, 3, uses_color=True, uses_brightness=True, uses_speed=True),
}

#: Effects that exist in the firmware table but are not exposed by the UI.
EXTRA_MODES: Final[dict[str, LedMode]] = {
    "static_dim": LedMode(
        "static_dim", "static_dim", 1, 2, uses_color=True, uses_brightness=True, uses_speed=False
    ),
}

NAME_TO_MODE: Final[dict[str, int | str]] = {
    "breathing": 0,
    "breath": 0,
    "rainbow": 1,
    "static": 2,
    "full": 2,
    "full_lighted": 2,
    "on": 2,
    "mode3": 3,
    "mode4": 4,
    "mode5": 5,
    "flash": 6,
    "off": 7,
    "mode8": 8,
    "static_dim": "static_dim",
}

PAIR_TO_MODE: Final[dict[tuple[int, int], int | str]] = {
    **{(mode.c1, mode.c2): mode.key for mode in MODES.values()},
    (1, 2): "static_dim",
}


def resolve_mode(value: int | str) -> tuple[int | str, LedMode]:
    """Resolve a mode name or index to ``(key, definition)``."""
    if isinstance(value, int) or (isinstance(value, str) and value.strip().isdigit()):
        index = int(value)
        if index not in MODES:
            raise ValueError(f"mode must be 0..8, got {index}")
        return index, MODES[index]
    name = value.strip().lower().replace("-", "_")
    if name in EXTRA_MODES:
        return name, EXTRA_MODES[name]
    if name in NAME_TO_MODE:
        key = NAME_TO_MODE[name]
        return key, MODES[key] if isinstance(key, int) else EXTRA_MODES[key]
    raise ValueError(f"unknown mode: {value!r}")


@dataclass(frozen=True, slots=True)
class LedState:
    """One per-profile LED record."""

    profile: int | None
    mode_key: int | str | None
    mode: str | None
    color: RGB
    brightness: int
    speed: int
    level: int
    c1: int
    c2: int
    raw: bytes

    def to_dict(self) -> dict[str, object]:
        return {
            "profile": self.profile,
            "mode": self.mode,
            "mode_key": self.mode_key,
            "color": "#{:02X}{:02X}{:02X}".format(*self.color),
            "rgb": list(self.color),
            "brightness": self.brightness,
            "speed": self.speed,
            "level": self.level,
            "c1": self.c1,
            "c2": self.c2,
            "raw": self.raw.hex(),
        }


def parse_led_record(record: bytes, profile: int | None = None) -> LedState:
    """Parse a 7-byte LED record."""
    record = bytes(record)
    if len(record) != LED_RECORD_SIZE:
        raise ValueError(f"LED record must be {LED_RECORD_SIZE} bytes, got {len(record)}")
    red, green, blue, c1, level, c2, speed = record
    mode_key = PAIR_TO_MODE.get((c1, c2))
    mode: str | None = None
    if isinstance(mode_key, int):
        mode = MODES[mode_key].name
    elif isinstance(mode_key, str):
        mode = EXTRA_MODES[mode_key].name
    return LedState(
        profile=profile,
        mode_key=mode_key,
        mode=mode,
        color=(red, green, blue),
        brightness=9 - level,
        speed=speed,
        level=level,
        c1=c1,
        c2=c2,
        raw=record,
    )


def validate_brightness(value: int) -> int:
    """Validate a brightness value in ``0..9``."""
    value = int(value)
    if not 0 <= value <= 9:
        raise ValueError(f"brightness must be 0..9, got {value}")
    return value


def validate_speed(value: int) -> int:
    """Validate an effect speed value in ``0..9``."""
    value = int(value)
    if not 0 <= value <= 9:
        raise ValueError(f"speed must be 0..9, got {value}")
    return value


def build_led_record(
    mode: int | str,
    color: RGB | str,
    brightness: int = 9,
    speed: int = 5,
) -> bytes:
    """Build a 7-byte LED record for *mode*."""
    _, definition = resolve_mode(mode)
    red, green, blue = parse_color(color)
    brightness = validate_brightness(brightness)
    speed = validate_speed(speed)
    level = 9 - brightness if definition.uses_brightness else 0
    return bytes([red, green, blue, definition.c1, level, definition.c2, speed])
