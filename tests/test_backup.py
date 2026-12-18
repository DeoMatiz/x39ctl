from __future__ import annotations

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
