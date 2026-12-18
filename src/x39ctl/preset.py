"""Full-device snapshots and presets (JSON)."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from ._version import __version__
from .device import Mouse
from .errors import X39Error
from .protocol import PROFILE_COUNT

SCHEMA_VERSION = 1


class PresetError(X39Error):
    """A preset is malformed or incompatible."""


def _check_schema(preset: dict[str, Any]) -> None:
    schema = preset.get("schema")
    if schema != SCHEMA_VERSION:
        raise PresetError(f"unsupported preset schema {schema!r}; expected {SCHEMA_VERSION}")


def snapshot(mouse: Mouse) -> dict[str, Any]:
    """Capture the active profile, all DPI stages and all LED records."""
    active = mouse.active_profile
    profiles: dict[str, Any] = {}
    for profile in range(PROFILE_COUNT):
        dpi = mouse.dpi.get_all(profile)
        led = mouse.led.get(profile)
        profiles[str(profile)] = {
            "dpi": dpi.to_dict(),
            "led": led.to_dict(),
        }
    return {
        "schema": SCHEMA_VERSION,
        "generator": f"x39ctl {__version__}",
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "device": mouse.info.to_dict(),
        "active_profile": active,
        "profiles": profiles,
    }


def save(preset: dict[str, Any], path: Path | str) -> Path:
    """Write a preset to *path*."""
    _check_schema(preset)
    target = Path(path).expanduser()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(preset, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return target


def load(path: Path | str) -> dict[str, Any]:
    """Read and validate a preset from *path*."""
    try:
        data = json.loads(Path(path).expanduser().read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise PresetError(f"cannot read preset {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise PresetError("preset must be a JSON object")
    _check_schema(data)
    if not isinstance(data.get("profiles"), dict):
        raise PresetError("preset is missing the 'profiles' object")
    return data


def _profile_section(preset: dict[str, Any], profile: int) -> dict[str, Any]:
    section = preset["profiles"].get(str(profile))
    if not isinstance(section, dict):
        raise PresetError(f"preset has no data for profile {profile}")
    return section


def apply(mouse: Mouse, preset: dict[str, Any], *, verify: bool = True) -> None:
    """Apply every DPI block and LED record from a preset."""
    _check_schema(preset)

    led_records: dict[int, bytes] = {}
    for profile in range(PROFILE_COUNT):
        section = _profile_section(preset, profile)
        dpi = section.get("dpi")
        led = section.get("led")
        if not isinstance(dpi, dict) or not isinstance(led, dict):
            raise PresetError(f"profile {profile}: missing 'dpi' or 'led' section")
        try:
            block = bytes.fromhex(str(dpi["raw"]))
            record = bytes.fromhex(str(led["raw"]))
        except (KeyError, ValueError) as exc:
            raise PresetError(f"profile {profile}: invalid raw data") from exc
        if len(record) != 7:
            raise PresetError(f"profile {profile}: LED record must be 7 bytes")
        mouse.dpi.restore(block, profile=profile, verify=verify)
        led_records[profile] = record

    mouse.led.restore(records=led_records, verify=verify)
