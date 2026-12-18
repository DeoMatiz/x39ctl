from __future__ import annotations

import pytest

from x39ctl.dpi import DpiController
from x39ctl.errors import VerificationError
from x39ctl.led import LedController


def test_dpi_set_and_get(dpi: DpiController) -> None:
    stage = dpi.set_stage(1, 200)
    assert (stage.x_dpi, stage.y_dpi, stage.stage) == (200, 200, 1)
    assert dpi.get_stage(1).x_dpi == 200
    assert dpi.get_stage(1).y_dpi == 200


def test_dpi_set_asymmetric(dpi: DpiController) -> None:
    stage = dpi.set_stage(2, 800, 1600, profile=0)
    assert (stage.x_dpi, stage.y_dpi) == (800, 1600)
    assert not stage.xy_linked


def test_dpi_active_stage(dpi: DpiController, transport) -> None:
    assert dpi.set_active_stage(4) == 4
    assert transport.memory[0x42] == 3  # firmware index of stage 4
    assert dpi.get_active_stage() == 4
    assert dpi.get_all().active_stage == 4


@pytest.mark.parametrize("stage", [1, 2, 3, 4, 5])
def test_dpi_active_stage_never_writes_five(dpi: DpiController, transport, stage: int) -> None:
    assert dpi.set_active_stage(stage) == stage
    assert transport.memory[0x42] == stage - 1
    assert dpi.get_active_stage() == stage


@pytest.mark.parametrize("stage", [0, 6, -1])
def test_dpi_active_stage_rejects_invalid_values(dpi: DpiController, stage: int) -> None:
    with pytest.raises(ValueError):
        dpi.set_active_stage(stage)


def test_dpi_restore_encodes_active_stage(dpi: DpiController, transport) -> None:
    original = dpi.get_all().raw
    dpi.set_active_stage(5)
    assert transport.memory[0x42] == 4
    dpi.restore(original)
    assert dpi.get_all().raw == original


def test_dpi_restore(dpi: DpiController) -> None:
    original = dpi.get_all().raw
    dpi.set_stage(1, 16000)
    dpi.set_stage(5, 200)
    dpi.restore(original)
    assert dpi.get_all().raw == original


def test_dpi_backup(dpi: DpiController) -> None:
    path = dpi.backup()
    assert path.exists()
    assert len(path.read_bytes()) == 32


def test_dpi_invalid_stage(dpi: DpiController) -> None:
    with pytest.raises(ValueError):
        dpi.set_stage(0, 200)
    with pytest.raises(ValueError):
        dpi.set_stage(6, 200)
    with pytest.raises(ValueError):
        dpi.set_stage(1, 51)


def test_dpi_verification_failure(transport, backups) -> None:
    controller = DpiController(transport, backups)  # type: ignore[arg-type]

    def broken_write(address: int, payload: bytes, *, length: int | None = None) -> None:
        pass

    transport.write_short = broken_write  # type: ignore[method-assign]
    with pytest.raises(VerificationError):
        controller.set_stage(1, 800)


def test_led_set_and_get(led: LedController) -> None:
    state = led.set("breathing", "#FF6600", brightness=7, speed=5)
    assert state.mode == "breathing"
    assert state.color == (255, 102, 0)
    assert state.brightness == 7
    assert state.speed == 5
    assert led.get().color == (255, 102, 0)


def test_led_partial_update_preserves_mode(led: LedController) -> None:
    led.set("flash", "red", brightness=5, speed=4)
    state = led.set(color="blue")
    assert state.mode == "flash"
    assert state.color == (0, 0, 255)
    assert state.brightness == 5


def test_led_off_and_on(led: LedController) -> None:
    assert led.off().mode == "off"
    state = led.on("lime")
    assert state.mode == "static"
    assert state.color == (128, 255, 0)


def test_led_unknown_mode(led: LedController) -> None:
    with pytest.raises(ValueError):
        led.set("party")


def test_led_palette(led: LedController) -> None:
    info = led.palette(["red", "green", "blue"])
    assert [state.color for state in info.states[:3]] == [(255, 0, 0), (0, 255, 0), (0, 0, 255)]
    assert info.states[3].color == (255, 0, 0)


def test_led_backup_and_restore(led: LedController) -> None:
    led.set("breathing", "red", brightness=9, speed=2)
    path = led.backup()
    led.set("flash", "blue", brightness=1, speed=9)
    led.restore(path)
    restored = led.get()
    assert restored.mode == "breathing"
    assert restored.color == (255, 0, 0)


def test_led_get_all(led: LedController) -> None:
    info = led.get_all()
    assert len(info.states) == 5
    assert info.active_profile == 0
