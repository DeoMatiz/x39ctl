from __future__ import annotations

from datetime import datetime
from pathlib import Path

import pytest

from x39ctl.backup import BackupStore, load_led_records
from x39ctl.errors import BackupError


def test_save_and_load_led(tmp_path: Path) -> None:
    store = BackupStore(tmp_path)
    records = {0: bytes.fromhex("01ffff02080103"), 1: bytes.fromhex("0000ff02040102")}
    path = store.save_led(records)
    assert load_led_records(path) == records


def test_save_dpi(tmp_path: Path) -> None:
    store = BackupStore(tmp_path)
    path = store.save_dpi(0, bytes(range(32)))
    assert path.read_bytes() == bytes(range(32))


def test_backups_with_equal_timestamps_do_not_overwrite(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    class FixedDatetime(datetime):
        @classmethod
        def now(cls, tz: object = None) -> FixedDatetime:
            return cls(2026, 1, 2, 3, 4, 5, 6789)

    monkeypatch.setattr("x39ctl.backup.datetime", FixedDatetime)
    store = BackupStore(tmp_path)
    first = store.save_dpi(0, b"\x01" * 32)
    second = store.save_dpi(0, b"\x02" * 32)
    assert first != second
    assert first.read_bytes() == b"\x01" * 32
    assert second.read_bytes() == b"\x02" * 32


def test_invalid_json(tmp_path: Path) -> None:
    path = tmp_path / "bad.json"
    path.write_text("not json", encoding="utf-8")
    with pytest.raises(BackupError):
        load_led_records(path)


def test_missing_records(tmp_path: Path) -> None:
    path = tmp_path / "bad.json"
    path.write_text('{"kind": "led"}', encoding="utf-8")
    with pytest.raises(BackupError):
        load_led_records(path)
