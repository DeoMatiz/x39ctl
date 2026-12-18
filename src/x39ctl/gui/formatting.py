"""Human-friendly names and descriptions shared by the GUI pages."""

from __future__ import annotations

from typing import Final

from ..protocol import EXTRA_MODES, MODES, LedMode, LedState

#: Display names for every effect key.
MODE_NAMES: Final[dict[int | str, str]] = {
    0: "Breathing",
    1: "Rainbow",
    2: "Static",
    3: "Mode 3",
    4: "Mode 4",
    5: "Mode 5",
    6: "Flash",
    7: "Off",
    8: "Mode 8",
    "static_dim": "Dim static",
}

#: Effects that exist in the firmware but are not exposed by the vendor UI.
EXPERIMENTAL_KEYS: Final[frozenset[int | str]] = frozenset({3, 4, 5, 8, "static_dim"})

#: Order in which effects appear in the lighting picker.
EFFECT_ORDER: Final[tuple[int | str, ...]] = (0, 1, 2, 6, 7, 3, 4, 5, 8, "static_dim")

MODE_DESCRIPTIONS: Final[dict[int | str, str]] = {
    0: "Smoothly pulses the selected colour. Brightness and speed are adjustable.",
    1: "Cycles through the full colour spectrum. The selected colour is stored but not shown.",
    2: "Solid light in the selected colour at full brightness.",
    3: "Experimental firmware effect. Colour, brightness and speed are accepted.",
    4: "Experimental firmware effect that is not documented by the vendor.",
    5: "Experimental firmware effect that is not documented by the vendor.",
    6: "Blinks the selected colour on and off. Speed controls the flash rate.",
    7: "Turns the lighting off on this profile.",
    8: "Experimental firmware effect with colour, brightness and speed control.",
    "static_dim": "Experimental: a solid colour that follows the brightness slider (no speed).",
}


def mode_name(key: int | str | None) -> str:
    """Return the display name of an effect key."""
    if key is None:
        return "Unknown effect"
    return MODE_NAMES.get(key, str(key))


def effect_name(state: LedState) -> str:
    """Display name for a parsed LED state, including unknown firmware pairs."""
    if state.mode_key is None:
        return f"Unknown ({state.c1},{state.c2})"
    return mode_name(state.mode_key)


def mode_description(key: int | str | None) -> str:
    """One-line explanation of an effect."""
    if key is None:
        return (
            "The mouse reports an effect that is not in the known table. Pick an effect to replace it, "
            "or leave it untouched."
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
