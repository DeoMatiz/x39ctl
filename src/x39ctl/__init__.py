"""Unofficial control library for the Redragon / E-YOOSO X-39 PRO gaming mouse."""

from __future__ import annotations

from ._version import __version__
from .backup import BackupStore
from .device import Mouse
from .dpi import DpiController, DpiInfo
from .errors import (
    BackupError,
    DeviceNotFoundError,
    ProtocolError,
    VerificationError,
    X39Error,
)
from .led import LedController, LedInfo
from .macro import (
    BUTTON_COUNT,
    MACRO_SLOT_COUNT,
    ButtonBinding,
    ButtonMap,
    MacroBinding,
    MacroBlock,
    MacroEvent,
    load_msmacro,
    macro_slot_address,
    parse_msmacro,
)
from .macro_controller import MacroController, MacroInfo
from .preset import PresetError, apply, load, save, snapshot
from .protocol import (
    DPI_BLOCK_SIZE,
    DPI_STAGE_COUNT,
    LED_RECORD_SIZE,
    MODES,
    PROFILE_COUNT,
    DpiBlock,
    DpiStage,
    LedMode,
    LedState,
    build_led_record,
    dpi_to_encoded,
    dpi_to_raw,
    encoded_to_dpi,
    parse_led_record,
    raw_to_dpi,
    resolve_mode,
)
from .transport import DeviceInfo, Transport, enumerate_devices

__all__ = [
    "BUTTON_COUNT",
    "DPI_BLOCK_SIZE",
    "DPI_STAGE_COUNT",
    "LED_RECORD_SIZE",
    "MACRO_SLOT_COUNT",
    "MODES",
    "PROFILE_COUNT",
    "BackupError",
    "BackupStore",
    "ButtonBinding",
    "ButtonMap",
    "DeviceInfo",
    "DeviceNotFoundError",
    "DpiBlock",
    "DpiController",
    "DpiInfo",
    "DpiStage",
    "LedController",
    "LedInfo",
    "LedMode",
    "LedState",
    "MacroBinding",
    "MacroBlock",
    "MacroController",
    "MacroEvent",
    "MacroInfo",
    "Mouse",
    "PresetError",
    "ProtocolError",
    "Transport",
    "VerificationError",
    "X39Error",
    "__version__",
    "apply",
    "build_led_record",
    "dpi_to_encoded",
    "dpi_to_raw",
    "encoded_to_dpi",
    "enumerate_devices",
    "load",
    "load_msmacro",
    "macro_slot_address",
    "parse_led_record",
    "parse_msmacro",
    "raw_to_dpi",
    "resolve_mode",
    "save",
    "snapshot",
]
