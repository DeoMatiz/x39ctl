"""Colour parsing and conversion helpers.

Colours are plain ``(r, g, b)`` tuples of integers in ``0..255``.
"""

from __future__ import annotations

import colorsys
from typing import Final

RGB = tuple[int, int, int]

NAMED_COLORS: Final[dict[str, RGB]] = {
    "black": (0, 0, 0),
    "white": (255, 255, 255),
    "red": (255, 0, 0),
    "green": (0, 255, 0),
    "blue": (0, 0, 255),
    "yellow": (255, 255, 0),
    "cyan": (0, 255, 255),
    "magenta": (255, 0, 255),
    "orange": (255, 128, 0),
    "pink": (255, 64, 160),
    "purple": (128, 0, 128),
    "lime": (128, 255, 0),
    "teal": (0, 128, 128),
    "gold": (255, 200, 0),
    "ice": (128, 200, 255),
}


def parse_color(value: str | RGB | list[int] | tuple[int, int, int]) -> RGB:
    """Parse ``#RRGGBB``, ``#RGB``, ``r,g,b``, a named colour or an RGB tuple."""
    rgb: tuple[int, ...]
    if isinstance(value, (tuple, list)):
        if len(value) != 3:
            raise ValueError("colour must have exactly three components")
        rgb = tuple(int(component) for component in value)
    elif isinstance(value, str):
        text = value.strip().lower()
        if text in NAMED_COLORS:
            return NAMED_COLORS[text]
        if text.startswith("#"):
            text = text[1:]
        if "," in text:
            parts = [part.strip() for part in text.split(",")]
            if len(parts) != 3:
                raise ValueError(f"invalid colour: {value!r}")
            rgb = tuple(int(part, 0) for part in parts)
        elif len(text) == 3:
            rgb = tuple(int(char * 2, 16) for char in text)
        elif len(text) == 6:
            rgb = (int(text[0:2], 16), int(text[2:4], 16), int(text[4:6], 16))
        else:
            raise ValueError(f"invalid colour: {value!r}")
    else:
        raise TypeError(f"unsupported colour value: {value!r}")

    if any(not 0 <= component <= 255 for component in rgb):
        raise ValueError(f"colour components must be in 0..255: {rgb}")
    return (rgb[0], rgb[1], rgb[2])


def is_color_literal(value: str) -> bool:
    """Return ``True`` if *value* looks like a colour rather than an option."""
    text = value.strip().lower()
    if text.startswith("#") or text in NAMED_COLORS or "," in text:
        return True
    return len(text) in (3, 6) and all(char in "0123456789abcdef" for char in text)


def color_to_hex(rgb: RGB) -> str:
    """Format an RGB tuple as ``#RRGGBB``."""
    return "#{:02X}{:02X}{:02X}".format(*rgb)


def rgb_to_hsv(rgb: RGB) -> tuple[int, int, int]:
    """Convert RGB to ``(hue 0..359, saturation 0..100, value 0..100)``."""
    hue, saturation, value = colorsys.rgb_to_hsv(*(component / 255.0 for component in rgb))
    return (round(hue * 360), round(saturation * 100), round(value * 100))
