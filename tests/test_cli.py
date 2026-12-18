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
