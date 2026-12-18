from __future__ import annotations

import pytest

from x39ctl.cli import build_parser, main


def test_parser_dpi_set() -> None:
    args = build_parser().parse_args(["dpi", "set", "1", "800"])
    assert args.command == "dpi"
    assert args.dpi_command == "set"
    assert args.stage == 1
    assert args.x == 800
    assert args.y is None
    assert args.profile is None


def test_parser_led_set() -> None:
    args = build_parser().parse_args(["led", "set", "breathing", "#FF6600", "-b", "7", "-s", "5"])
    assert args.mode == "breathing"
    assert args.color == "#FF6600"
    assert args.brightness == 7
    assert args.speed == 5


def test_version_exits_cleanly() -> None:
    with pytest.raises(SystemExit) as excinfo:
        main(["--version"])
    assert excinfo.value.code == 0


def test_help_exits_cleanly() -> None:
    with pytest.raises(SystemExit) as excinfo:
        build_parser().parse_args(["--help"])
    assert excinfo.value.code == 0


def test_parser_macro_set() -> None:
    args = build_parser().parse_args(
        ["macro", "set", "3", "1:1:0", "132:40:0", "--bind", "5", "--loops", "2", "--no-apply", "-p", "4"]
    )
    assert args.command == "macro"
    assert args.macro_command == "set"
    assert args.slot == 3
    assert args.events == ["1:1:0", "132:40:0"]
    assert args.bind == 5
    assert args.loops == 2
    assert args.apply is False
    assert args.profile == 4


def test_parser_macro_bind_and_restore() -> None:
    args = build_parser().parse_args(["macro", "bind", "4", "2", "--json"])
    assert (args.button, args.slot, args.loops, args.apply, args.json) == (4, 2, 1, True, True)
    args = build_parser().parse_args(["macro", "restore", "backup.json", "--no-apply"])
    assert (args.file, args.apply) == ("backup.json", False)


def test_macro_tables_render(macros, transport) -> None:
    from x39ctl.cli import _bindings_table, _events_table, _macro_table
    from x39ctl.macro import MacroEvent

    macros.set_slot(2, [MacroEvent(1, 1, 0), MacroEvent(1, 1, 1)])
    macros.bind(5, 2, loops=2)
    info = macros.get_all()
    slots = _macro_table(info)
    assert "0x0478" in slots
    assert "0x1350" in slots
    assert "p0:b5" in slots
    assert "unprogrammed" in slots
    bindings = _bindings_table(info)
    assert "macro slot 2, loops 2" in bindings
    events = _events_table(info.slot(2))
    assert "01 01 00" in events and "01 01 01" in events
    assert _events_table(info.slot(1)) == "unprogrammed (all 0xFF)"
