from __future__ import annotations

from pathlib import Path

import pytest

from x39ctl.dpi import DpiController
from x39ctl.errors import VerificationError
from x39ctl.led import LedController
from x39ctl.macro import (
    DEFAULT_BUTTON_ENTRIES,
    DEFAULT_EXTRA_ENTRIES,
    DEFAULT_SIDE_ENTRIES,
    MACRO_PAYLOAD_SIZE,
    MacroEvent,
    macro_slot_address,
)
from x39ctl.macro_controller import MacroController
from x39ctl.protocol import PROFILE_ADDRESSES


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


# --------------------------------------------------------------------------- #
# Button maps and macros
# --------------------------------------------------------------------------- #
def test_macro_get_all(macros: MacroController) -> None:
    info = macros.get_all()
    assert len(info.maps) == 5
    assert len(info.slots) == 20
    assert all(block.is_unprogrammed for block in info.slots)
    assert info.active_profile == 0
    data = info.to_dict()
    assert data["slots"][0]["address"] == "0x0478"
    assert data["slots"][-1]["address"] == "0x1350"


def test_macro_set_slot_writes_1024_byte_report(macros: MacroController, transport) -> None:
    events = [MacroEvent(1, 1, 0), MacroEvent(1, 1, 1)]
    block = macros.set_slot(3, events)
    assert block.events == tuple(events)
    assert macros.get_slot(3).events == tuple(events)

    address, payload, size, extra = transport.report04_writes[-1]
    assert address == macro_slot_address(3)
    assert size == 1024
    assert extra == 0x30
    assert len(payload) == MACRO_PAYLOAD_SIZE
    assert payload[:6] == bytes((1, 1, 0, 1, 1, 1))


def test_macro_clear_slot(macros: MacroController) -> None:
    macros.set_slot(4, [MacroEvent(2, 30, 0)])
    cleared = macros.clear_slot(4)
    assert cleared.events == ()
    assert macros.get_slot(4).events == ()


def test_macro_bind_applies_vendor_sequence(macros: MacroController, transport) -> None:
    transport.commits.clear()
    button_map = macros.bind(5, 2, loops=3)
    assert button_map.entry(5) == bytes((0x91, 1, 3, 0))
    assert macros.get_map().binding_at(5).label == "macro slot 2, loops 3"

    written = [(address, size, extra) for address, _payload, size, extra in transport.report04_writes]
    assert written[:5] == [(address, 256, 0) for address in PROFILE_ADDRESSES]
    assert written[5] == (macro_slot_address(2), 1024, 0x30)
    assert transport.commits == [0x04, 0x01, 0x02, 0x08, 0x10]

    headers = [packet[:5] for packet in transport.packets]
    assert bytes((0x03, 0xF3, 0x20, 0x00, 0x20)) in headers
    assert bytes((0x03, 0xF3, 0x46, 0x04, 0x32)) in headers


def test_macro_apply_only_writes_used_slots(macros: MacroController, transport) -> None:
    transport.report04_writes.clear()
    macros.apply()
    assert all(size == 256 for _address, _payload, size, _extra in transport.report04_writes)

    macros.bind(4, 5)
    transport.report04_writes.clear()
    macros.apply()
    slots = [(address, size) for address, _payload, size, _extra in transport.report04_writes if size == 1024]
    assert slots == [(macro_slot_address(5), 1024)]


def test_macro_bind_side_button_keeps_main_entries(macros: MacroController, transport) -> None:
    button_map = macros.bind("s5", 2, loops=3)
    assert button_map.entry("s5") == bytes((0x91, 1, 3, 0))
    assert button_map.entry("m5") == bytes((0x8A, 0, 0, 0))
    assert macros.get_map().binding_at("side:5").label == "macro slot 2, loops 3"
    assert macros.get_map().binding_at("m5").kind == "function"

    info = macros.get_all()
    assert info.slot_usage()[2] == ((0, 11),)
    used_by = info.to_dict()["slots"][1]["used_by"]
    assert used_by[0]["button"] == 11
    assert used_by[0]["button_name"] == "side 5"
    assert used_by[0]["button_short"] == "s5"

    restored = macros.unbind("s5")
    assert restored.entry("s5") == DEFAULT_SIDE_ENTRIES[4] == bytes((0x90, 0, 0x22, 0))
    assert restored.entry("m5") == bytes((0x8A, 0, 0, 0))
    assert restored.binding_at("s5").kind == "function"


def test_macro_bind_extra_button(macros: MacroController) -> None:
    macros.bind("e1", 4)
    assert macros.get_map().entry("e1") == bytes((0x91, 3, 1, 0))
    assert macros.get_map().binding_at("e2").kind == "function"
    macros.unbind("extra:1")
    assert macros.get_map().entry("e1") == DEFAULT_EXTRA_ENTRIES[0]


def test_macro_bind_without_apply_only_writes_one_map(macros: MacroController, transport) -> None:
    transport.report04_writes.clear()
    macros.bind(2, 1, apply=False)
    assert [size for _address, _payload, size, _extra in transport.report04_writes] == [256]
    assert macros.get_map().binding_at(2).slot == 1


def test_macro_unbind_restores_factory_function(macros: MacroController) -> None:
    macros.bind(2, 1)
    restored = macros.unbind(2)
    assert restored.entry(2) == DEFAULT_BUTTON_ENTRIES[1]
    assert macros.get_map().binding_at(2).kind == "function"


def test_macro_unbind_left_button_is_safe(macros: MacroController) -> None:
    macros.bind(1, 1)
    restored = macros.unbind(1)
    assert restored.entry(1) == bytes((0x81, 0, 0, 0))


def test_macro_bind_profile(macros: MacroController) -> None:
    macros.bind(3, 6, profile=3)
    assert macros.get_map(3).binding_at(3).slot == 6
    assert macros.get_map(0).binding_at(3).slot is None


def test_macro_validation(macros: MacroController) -> None:
    with pytest.raises(ValueError):
        macros.bind(0, 1)
    with pytest.raises(ValueError):
        macros.bind(21, 1)
    with pytest.raises(ValueError):
        macros.bind("s13", 1)
    with pytest.raises(ValueError):
        macros.bind("bogus", 1)
    with pytest.raises(ValueError):
        macros.unbind("main:0")
    with pytest.raises(ValueError):
        macros.bind(1, 21)
    with pytest.raises(ValueError):
        macros.bind(1, 1, loops=0)
    with pytest.raises(ValueError):
        macros.get_slot(21)
    with pytest.raises(ValueError):
        macros.get_map(profile=5)


def test_macro_verification_failure(macros: MacroController, transport) -> None:
    def broken_write(address: int, payload: bytes, *, size: int = 256, extra: int = 0) -> None:
        pass

    transport.write_report04 = broken_write  # type: ignore[method-assign]
    with pytest.raises(VerificationError):
        macros.set_slot(1, [MacroEvent(1, 1, 0)])


def test_macro_dry_run_leaves_device_untouched(macros: MacroController, transport) -> None:
    transport.dry_run = True
    block = macros.set_slot(2, [MacroEvent(1, 1, 0)])
    assert block.events == (MacroEvent(1, 1, 0),)
    assert transport.memory[macro_slot_address(2) : macro_slot_address(2) + 3] == b"\xff\xff\xff"


def test_macro_backup_and_restore(macros: MacroController) -> None:
    macros.set_slot(1, [MacroEvent(1, 1, 0)])
    macros.bind(4, 1)
    original = macros.get_all()
    path = macros.backup()
    assert path.exists()

    macros.set_slot(1, [MacroEvent(2, 30, 0)])
    macros.unbind(4)
    macros.bind(6, 9)
    restored = macros.restore(path)

    assert restored.slots[0].events == original.slots[0].events
    for profile in range(5):
        assert restored.maps[profile].raw == original.maps[profile].raw


def test_macro_restore_rejects_empty_backup(macros: MacroController, tmp_path: Path) -> None:
    path = tmp_path / "empty.json"
    path.write_text('{"kind": "macros", "maps": {}, "slots": {}}', encoding="utf-8")
    with pytest.raises(ValueError):
        macros.restore(path)
