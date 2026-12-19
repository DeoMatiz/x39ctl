"""Local backups of device state."""

from __future__ import annotations

import json
import os
from collections.abc import Mapping
from datetime import datetime
from pathlib import Path
from typing import Any

from .errors import BackupError

DEFAULT_BACKUP_DIR = Path.home() / ".x39ctl" / "backups"


def default_backup_dir() -> Path:
    """Return the backup directory, honouring ``X39CTL_BACKUP_DIR``."""
    override = os.environ.get("X39CTL_BACKUP_DIR")
    return Path(override).expanduser() if override else DEFAULT_BACKUP_DIR


class BackupStore:
    """Write timestamped backups of DPI blocks, LED records and presets."""

    def __init__(self, directory: Path | str | None = None) -> None:
        self.directory = Path(directory).expanduser() if directory else default_backup_dir()

    def _target(self, prefix: str, suffix: str) -> Path:
        try:
            self.directory.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise BackupError(f"cannot create backup directory {self.directory}: {exc}") from exc
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        candidate = self.directory / f"{prefix}_{stamp}{suffix}"
        sequence = 1
        # Windows clocks can be coarse enough for rapid back-to-back saves to
        # share a timestamp; never overwrite an earlier backup in that case.
        while candidate.exists():
            candidate = self.directory / f"{prefix}_{stamp}_{sequence}{suffix}"
            sequence += 1
        return candidate

    def save_dpi(self, profile: int, raw: bytes) -> Path:
        """Save a 32-byte DPI block as raw binary."""
        path = self._target(f"dpi_p{profile}", ".bin")
        path.write_bytes(bytes(raw))
        return path

    def save_led(self, records: dict[int, bytes], profile: int | None = None) -> Path:
        """Save LED records (7 bytes each) as JSON."""
        label = f"p{profile}" if profile is not None else "all"
        path = self._target(f"led_{label}", ".json")
        payload = {
            "kind": "led",
            "saved_at": datetime.now().isoformat(timespec="seconds"),
            "records": {str(index): bytes(record).hex() for index, record in records.items()},
        }
        path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        return path

    def save_preset(self, preset: dict[str, Any]) -> Path:
        """Save a full preset dictionary as JSON."""
        path = self._target("preset", ".json")
        path.write_text(json.dumps(preset, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return path

    def save_macros(
        self,
        *,
        maps: Mapping[int, bytes] | None = None,
        slots: Mapping[int, bytes] | None = None,
    ) -> Path:
        """Save profile button maps (175 bytes) and macro slots (200 bytes) as JSON."""
        path = self._target("macros", ".json")
        payload = {
            "kind": "macros",
            "saved_at": datetime.now().isoformat(timespec="seconds"),
            "maps": {str(profile): bytes(raw).hex() for profile, raw in (maps or {}).items()},
            "slots": {str(slot): bytes(raw).hex() for slot, raw in (slots or {}).items()},
        }
        path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        return path


def load_json(path: Path | str) -> dict[str, Any]:
    """Load a JSON object, raising :class:`BackupError` on failure."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise BackupError(f"cannot read {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise BackupError(f"{path}: expected a JSON object")
    return data


def load_led_records(path: Path | str) -> dict[int, bytes]:
    """Load LED records from a backup file."""
    data = load_json(path)
    raw = data.get("records")
    if not isinstance(raw, dict):
        raise BackupError(f"{path}: missing 'records' object")
    records: dict[int, bytes] = {}
    for key, value in raw.items():
        try:
            records[int(key)] = bytes.fromhex(str(value))
        except (TypeError, ValueError) as exc:
            raise BackupError(f"{path}: invalid record for profile {key}") from exc
    return records


def _load_hex_map(path: Path | str, data: dict[str, Any], key: str) -> dict[int, bytes]:
    raw = data.get(key, {})
    if not isinstance(raw, dict):
        raise BackupError(f"{path}: '{key}' must be an object")
    result: dict[int, bytes] = {}
    for index, value in raw.items():
        try:
            result[int(index)] = bytes.fromhex(str(value))
        except (TypeError, ValueError) as exc:
            raise BackupError(f"{path}: invalid {key} entry {index!r}") from exc
    return result


def load_macros_backup(path: Path | str) -> tuple[dict[int, bytes], dict[int, bytes]]:
    """Load ``(maps, slots)`` raw payloads from a macro backup file."""
    data = load_json(path)
    return _load_hex_map(path, data, "maps"), _load_hex_map(path, data, "slots")
