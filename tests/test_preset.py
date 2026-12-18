from __future__ import annotations

from pathlib import Path

import pytest

from x39ctl.device import Mouse
from x39ctl.preset import PresetError, apply, load, save, snapshot


def test_snapshot_shape(mouse: Mouse) -> None:
    data = snapshot(mouse)
    assert data["schema"] == 1
    assert data["active_profile"] == 0
    assert set(data["profiles"]) == {"0", "1", "2", "3", "4"}
    assert len(data["profiles"]["0"]["dpi"]["raw"]) == 64
    assert len(data["profiles"]["0"]["led"]["raw"]) == 14


def test_snapshot_apply_roundtrip(mouse: Mouse) -> None:
    before = snapshot(mouse)
    mouse.dpi.set_stage(1, 16000)
    mouse.led.set("flash", "blue", brightness=1, speed=9)
    apply(mouse, before)
    after = snapshot(mouse)
    for profile in range(5):
        assert after["profiles"][str(profile)]["dpi"]["raw"] == before["profiles"][str(profile)]["dpi"]["raw"]
        assert after["profiles"][str(profile)]["led"]["raw"] == before["profiles"][str(profile)]["led"]["raw"]


def test_save_and_load(mouse: Mouse, tmp_path: Path) -> None:
    data = snapshot(mouse)
    path = save(data, tmp_path / "preset.json")
    loaded = load(path)
    assert loaded == data


def test_invalid_schema(tmp_path: Path) -> None:
    path = tmp_path / "bad.json"
    path.write_text('{"schema": 99}', encoding="utf-8")
    with pytest.raises(PresetError):
        load(path)


def test_missing_profiles(tmp_path: Path) -> None:
    path = tmp_path / "bad.json"
    path.write_text('{"schema": 1}', encoding="utf-8")
    with pytest.raises(PresetError):
        load(path)
