"""Command-line interface for :mod:`x39ctl`."""

from __future__ import annotations

import argparse
import json
import logging
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from ._version import __version__
from .device import Mouse
from .dpi import DpiInfo
from .errors import X39Error
from .led import LedInfo
from .macro import MacroBlock, MacroEvent, load_msmacro, macro_slot_address, parse_button
from .macro_controller import MacroInfo
from .preset import apply as apply_preset
from .preset import load as load_preset
from .preset import save as save_preset
from .preset import snapshot as snapshot_preset
from .protocol import DpiStage, LedState
from .transport import DeviceInfo, enumerate_devices

log = logging.getLogger(__name__)


# --------------------------------------------------------------------------- #
# Formatting helpers
# --------------------------------------------------------------------------- #
def _dpi_table(info: DpiInfo) -> str:
    lines = [f"DPI stages (profile {info.profile}):", "  #   X DPI   Y DPI   link"]
    for stage in info.stages:
        mark = "*" if info.active_stage == stage.stage else " "
        lines.append(f"{mark} {stage.stage}  {stage.x_dpi:>6}  {stage.y_dpi:>6}  {stage.link:>5}")
    return "\n".join(lines)


def _led_table(info: LedInfo) -> str:
    lines = ["RGB lighting:", "  profile  mode          colour    brightness  speed"]
    for state in info.states:
        mode = state.mode or f"raw({state.c1},{state.c2})"
        colour = "#{:02X}{:02X}{:02X}".format(*state.color)
        mark = "*" if state.profile == info.active_profile else " "
        lines.append(
            f"{mark} {state.profile}      {mode:<12}  {colour}  {state.brightness:>8}/9  {state.speed:>4}/9"
        )
    return "\n".join(lines)


def _device_lines(info: DeviceInfo, active_profile: int) -> list[str]:
    product = info.product or "X-39 PRO"
    lines = [
        f"Device : {product}",
        f"VID/PID: 0x{info.vendor_id:04X}:0x{info.product_id:04X}"
        + (f"   serial: {info.serial}" if info.serial else ""),
        f"Profile: {active_profile}",
    ]
    return lines


def _stage_line(stage: DpiStage) -> str:
    return (
        f"stage {stage.stage}: X={stage.x_dpi} DPI, Y={stage.y_dpi} DPI, "
        f"link={stage.link}, raw=0x{stage.x_raw:04X}/0x{stage.y_raw:04X}"
    )


def _led_line(state: LedState) -> str:
    mode = state.mode or f"raw(C1={state.c1},C2={state.c2})"
    colour = "#{:02X}{:02X}{:02X}".format(*state.color)
    return (
        f"profile {state.profile}: {mode}, colour={colour}, "
        f"brightness={state.brightness}/9, speed={state.speed}/9, raw={state.raw.hex(' ')}"
    )


def _events_table(block: MacroBlock) -> str:
    if block.is_unprogrammed:
        return "unprogrammed (all 0xFF)"
    if block.is_empty:
        return "empty (no events)"
    lines = ["  #  map  lo  hi  bytes      hint"]
    for index, event in enumerate(block.events, 1):
        hint = event.hint or ""
        lines.append(
            f"{index:>3}  {event.map:>3}  {event.data_lo:>2}  {event.data_hi:>2}  "
            f"{event.hex:<9}  {hint}".rstrip()
        )
    return "\n".join(lines)


def _macro_table(info: MacroInfo) -> str:
    usage = info.slot_usage()
    lines = [
        f"Macro slots (active profile {info.active_profile}):",
        "  slot  address  events  used by            events",
    ]
    for index, block in enumerate(info.slots, 1):
        address = f"0x{macro_slot_address(index):04X}"
        if block.is_unprogrammed:
            state, summary = "-", "(unprogrammed)"
        elif block.is_empty:
            state, summary = "0", "(empty)"
        else:
            state = str(len(block.events))
            summary = " ".join(event.describe() for event in block.events[:3])
            if len(block.events) > 3:
                summary += f" ... (+{len(block.events) - 3})"
        used = (
            ", ".join(f"p{profile}:{parse_button(button).short}" for profile, button in usage.get(index, ()))
            or "-"
        )
        lines.append(f"  {index:>4}  {address}  {state:>6}  {used:<17}  {summary}")
    return "\n".join(lines)


def _bindings_table(info: MacroInfo, *, show_all: bool = False) -> str:
    lines = [
        "Button bindings (non-factory entries; m = main, s = side, e = extra):",
        "  profile  button   entry        binding",
    ]
    for profile, button_map in enumerate(info.maps):
        mark = "*" if profile == info.active_profile else " "
        rows = [binding for binding in button_map.bindings if show_all or not binding.is_default]
        if not rows:
            lines.append(f"  {mark}{profile:<6}  (factory defaults)")
            continue
        for binding in rows:
            lines.append(
                f"  {mark}{profile:<6}  {binding.button_name:<7}  {binding.raw.hex(' ')}  {binding.label}"
            )
    return "\n".join(lines)


def _macro_line(slot: int, block: MacroBlock) -> str:
    label = (
        "unprogrammed"
        if block.is_unprogrammed
        else ("empty" if block.is_empty else f"{len(block.events)} event(s)")
    )
    return f"macro slot {slot} (0x{macro_slot_address(slot):04X}): {label}"


def _json(data: Any) -> None:
    print(json.dumps(data, indent=2, ensure_ascii=False))


def _read_dpi_block_file(path: Path) -> bytes:
    if path.suffix.lower() == ".json":
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or "raw" not in data:
            raise ValueError(f"{path}: expected a JSON object with a 'raw' field")
        return bytes.fromhex(str(data["raw"]))
    return path.read_bytes()


# --------------------------------------------------------------------------- #
# Commands
# --------------------------------------------------------------------------- #
def _cmd_info(args: argparse.Namespace) -> int:
    with Mouse(dry_run=args.dry_run) as mouse:
        dpi = mouse.dpi.get_all()
        led = mouse.led.get_all()
        device = mouse.info
        active = led.active_profile
    if args.json:
        _json(
            {
                "device": device.to_dict(),
                "active_profile": active,
                "dpi": dpi.to_dict(),
                "led": led.to_dict(),
            }
        )
        return 0
    print("\n".join(_device_lines(device, active)))
    print()
    print(_dpi_table(dpi))
    print()
    print(_led_table(led))
    return 0


def _cmd_devices(args: argparse.Namespace) -> int:
    devices = enumerate_devices()
    if args.json:
        _json([device.to_dict() for device in devices])
        return 0
    if not devices:
        print("No X-39 PRO HID interfaces found.")
        return 1
    for device in devices:
        print(
            f"{device.product or 'X-39 PRO'}: "
            f"usage_page={device.usage_page:#06x} usage={device.usage} "
            f"path={device.path!r}"
        )
    return 0


def _cmd_dpi_list(args: argparse.Namespace) -> int:
    with Mouse(dry_run=args.dry_run) as mouse:
        info = mouse.dpi.get_all(args.profile)
    if args.json:
        _json(info.to_dict())
    else:
        print(_dpi_table(info))
    return 0


def _cmd_dpi_get(args: argparse.Namespace) -> int:
    with Mouse(dry_run=args.dry_run) as mouse:
        stage = mouse.dpi.get_stage(args.stage, args.profile)
    if args.json:
        _json(stage.to_dict())
    else:
        print(_stage_line(stage))
    return 0


def _cmd_dpi_set(args: argparse.Namespace) -> int:
    with Mouse(dry_run=args.dry_run) as mouse:
        stage = mouse.dpi.set_stage(
            args.stage,
            args.x,
            args.y,
            link=not args.no_link,
            profile=args.profile,
        )
    print(_stage_line(stage) + (" (dry run)" if args.dry_run else " (verified)"))
    return 0


def _cmd_dpi_stage(args: argparse.Namespace) -> int:
    with Mouse(dry_run=args.dry_run) as mouse:
        if args.stage is None:
            active = mouse.dpi.get_active_stage(args.profile)
            print(f"active DPI stage: {active}")
        else:
            active = mouse.dpi.set_active_stage(args.stage, profile=args.profile)
            print(f"active DPI stage set to {active}" + (" (dry run)" if args.dry_run else " (verified)"))
    return 0


def _cmd_dpi_backup(args: argparse.Namespace) -> int:
    with Mouse(dry_run=args.dry_run) as mouse:
        path = mouse.dpi.backup(args.profile)
    print(f"saved DPI block to {path}")
    return 0


def _cmd_dpi_restore(args: argparse.Namespace) -> int:
    block = _read_dpi_block_file(Path(args.file).expanduser())
    with Mouse(dry_run=args.dry_run) as mouse:
        info = mouse.dpi.restore(block, profile=args.profile)
    print(_dpi_table(info))
    return 0


def _cmd_led_list(args: argparse.Namespace) -> int:
    with Mouse(dry_run=args.dry_run) as mouse:
        info = mouse.led.get_all()
    if args.json:
        _json(info.to_dict())
    else:
        print(_led_table(info))
    return 0


def _cmd_led_get(args: argparse.Namespace) -> int:
    with Mouse(dry_run=args.dry_run) as mouse:
        state = mouse.led.get(args.profile)
    if args.json:
        _json(state.to_dict())
    else:
        print(_led_line(state))
    return 0


def _cmd_led_set(args: argparse.Namespace) -> int:
    with Mouse(dry_run=args.dry_run) as mouse:
        state = mouse.led.set(
            mode=args.mode,
            color=args.color,
            brightness=args.brightness,
            speed=args.speed,
            profile=args.profile,
        )
    print(_led_line(state) + (" (dry run)" if args.dry_run else " (verified)"))
    return 0


def _cmd_led_mode(args: argparse.Namespace) -> int:
    with Mouse(dry_run=args.dry_run) as mouse:
        state = mouse.led.set(mode=args.mode, profile=args.profile)
    print(_led_line(state) + (" (dry run)" if args.dry_run else " (verified)"))
    return 0


def _cmd_led_color(args: argparse.Namespace) -> int:
    with Mouse(dry_run=args.dry_run) as mouse:
        state = mouse.led.set(color=args.color, profile=args.profile)
    print(_led_line(state) + (" (dry run)" if args.dry_run else " (verified)"))
    return 0


def _cmd_led_brightness(args: argparse.Namespace) -> int:
    with Mouse(dry_run=args.dry_run) as mouse:
        state = mouse.led.set(brightness=args.value, profile=args.profile)
    print(_led_line(state) + (" (dry run)" if args.dry_run else " (verified)"))
    return 0


def _cmd_led_speed(args: argparse.Namespace) -> int:
    with Mouse(dry_run=args.dry_run) as mouse:
        state = mouse.led.set(speed=args.value, profile=args.profile)
    print(_led_line(state) + (" (dry run)" if args.dry_run else " (verified)"))
    return 0


def _cmd_led_off(args: argparse.Namespace) -> int:
    with Mouse(dry_run=args.dry_run) as mouse:
        state = mouse.led.off(profile=args.profile)
    print(_led_line(state) + (" (dry run)" if args.dry_run else " (verified)"))
    return 0


def _cmd_led_on(args: argparse.Namespace) -> int:
    with Mouse(dry_run=args.dry_run) as mouse:
        state = mouse.led.on(args.color, profile=args.profile)
    print(_led_line(state) + (" (dry run)" if args.dry_run else " (verified)"))
    return 0


def _cmd_led_palette(args: argparse.Namespace) -> int:
    with Mouse(dry_run=args.dry_run) as mouse:
        info = mouse.led.palette(args.colors)
    for state in info.states:
        print(_led_line(state) + (" (dry run)" if args.dry_run else " (verified)"))
    return 0


def _cmd_led_cycle(args: argparse.Namespace) -> int:
    with Mouse(dry_run=args.dry_run) as mouse:
        state = mouse.led.cycle(args.seconds, step=args.step, profile=args.profile)
    print(_led_line(state))
    return 0


def _cmd_led_backup(args: argparse.Namespace) -> int:
    with Mouse(dry_run=args.dry_run) as mouse:
        path = mouse.led.backup(args.profile)
    print(f"saved LED records to {path}")
    return 0


def _cmd_led_restore(args: argparse.Namespace) -> int:
    with Mouse(dry_run=args.dry_run) as mouse:
        info = mouse.led.restore(path=Path(args.file).expanduser(), profile=args.profile)
    for state in info.states:
        print(_led_line(state) + (" (dry run)" if args.dry_run else " (verified)"))
    return 0


def _cmd_preset_save(args: argparse.Namespace) -> int:
    with Mouse(dry_run=args.dry_run) as mouse:
        preset = snapshot_preset(mouse)
    path = save_preset(preset, args.file)
    print(f"saved preset to {path}")
    return 0


def _cmd_preset_apply(args: argparse.Namespace) -> int:
    preset = load_preset(args.file)
    with Mouse(dry_run=args.dry_run) as mouse:
        apply_preset(mouse, preset)
    print(f"applied preset from {args.file}")
    return 0


def _cmd_preset_show(args: argparse.Namespace) -> int:
    preset = load_preset(args.file)
    _json(preset)
    return 0


# --------------------------------------------------------------------------- #
# Macros and button bindings
# --------------------------------------------------------------------------- #
def _cmd_macro_list(args: argparse.Namespace) -> int:
    with Mouse(dry_run=args.dry_run) as mouse:
        info = mouse.macros.get_all()
    if args.json:
        _json(info.to_dict())
        return 0
    print(_macro_table(info))
    print()
    print(_bindings_table(info))
    return 0


def _cmd_macro_show(args: argparse.Namespace) -> int:
    with Mouse(dry_run=args.dry_run) as mouse:
        block = mouse.macros.get_slot(args.slot)
    if args.json:
        data = block.to_dict()
        data.update({"slot": args.slot, "address": f"0x{macro_slot_address(args.slot):04X}"})
        _json(data)
        return 0
    print(_macro_line(args.slot, block))
    print(_events_table(block))
    if args.raw:
        print(f"raw: {block.raw.hex(' ')}")
    return 0


def _parse_events(args: argparse.Namespace) -> list[MacroEvent]:
    if args.from_msmacro and args.events:
        raise ValueError("give either event triples or --from-msmacro, not both")
    if args.from_msmacro:
        events = load_msmacro(Path(args.from_msmacro).expanduser())
    else:
        events = [MacroEvent.parse(token) for token in args.events]
    if args.empty:
        events = []
    return events


def _cmd_macro_set(args: argparse.Namespace) -> int:
    events = _parse_events(args)
    apply = args.apply and not args.bind
    with Mouse(dry_run=args.dry_run) as mouse:
        block = mouse.macros.set_slot(args.slot, events, apply=apply)
        bound = None
        if args.bind is not None:
            bound = mouse.macros.bind(args.bind, args.slot, args.loops, profile=args.profile)
    if args.json:
        data = block.to_dict()
        data.update({"slot": args.slot, "applied": apply or args.bind is not None})
        if bound is not None:
            data["binding"] = bound.binding_at(args.bind).to_dict()
        _json(data)
        return 0
    print(_macro_line(args.slot, block))
    print(_events_table(block))
    if bound is not None:
        ref = parse_button(args.bind)
        print(
            f"{ref.name} ({ref.short}): {bound.binding_at(ref).label}"
            + (" (dry run)" if args.dry_run else " (verified)")
        )
    else:
        print("(dry run)" if args.dry_run else ("(applied)" if apply else "(written)"))
    return 0


def _cmd_macro_clear(args: argparse.Namespace) -> int:
    with Mouse(dry_run=args.dry_run) as mouse:
        block = mouse.macros.clear_slot(args.slot, apply=args.apply)
    if args.json:
        _json(block.to_dict())
        return 0
    print(f"cleared {_macro_line(args.slot, block)}")
    print("(dry run)" if args.dry_run else "(verified)")
    return 0


def _cmd_macro_bind(args: argparse.Namespace) -> int:
    ref = parse_button(args.button)
    with Mouse(dry_run=args.dry_run) as mouse:
        button_map = mouse.macros.bind(
            ref,
            args.slot,
            args.loops,
            profile=args.profile,
            apply=args.apply,
        )
        profile = mouse.active_profile if args.profile is None else args.profile
        bound = button_map.binding_at(ref)
        if args.json:
            _json({"profile": profile, "apply": args.apply, "binding": bound.to_dict()})
            return 0
    print(
        f"profile {profile} {ref.name} ({ref.short}): {bound.label} "
        + ("(dry run)" if args.dry_run else ("(verified)" if args.apply else "(written without apply)"))
    )
    return 0


def _cmd_macro_unbind(args: argparse.Namespace) -> int:
    ref = parse_button(args.button)
    with Mouse(dry_run=args.dry_run) as mouse:
        button_map = mouse.macros.unbind(
            ref,
            profile=args.profile,
            apply=args.apply,
        )
        profile = mouse.active_profile if args.profile is None else args.profile
        bound = button_map.binding_at(ref)
        if args.json:
            _json({"profile": profile, "apply": args.apply, "binding": bound.to_dict()})
            return 0
    print(
        f"profile {profile} {ref.name} ({ref.short}): {bound.label} "
        + ("(dry run)" if args.dry_run else ("(verified)" if args.apply else "(written without apply)"))
    )
    return 0


def _cmd_macro_apply(args: argparse.Namespace) -> int:
    with Mouse(dry_run=args.dry_run) as mouse:
        info = mouse.macros.apply()
    if args.json:
        _json(info.to_dict())
        return 0
    print(_macro_table(info))
    print("(dry run)" if args.dry_run else "(applied and verified)")
    return 0


def _cmd_macro_backup(args: argparse.Namespace) -> int:
    with Mouse(dry_run=args.dry_run) as mouse:
        path = mouse.macros.backup()
    print(f"saved button maps and macro slots to {path}")
    return 0


def _cmd_macro_restore(args: argparse.Namespace) -> int:
    with Mouse(dry_run=args.dry_run) as mouse:
        info = mouse.macros.restore(Path(args.file).expanduser(), apply=args.apply)
    if args.json:
        _json(info.to_dict())
        return 0
    print(_macro_table(info))
    print("(dry run)" if args.dry_run else "(restored and verified)")
    return 0


def _cmd_gui(args: argparse.Namespace) -> int:
    try:
        from .gui import main as gui_main

        return gui_main(["--dry-run"] if args.dry_run else [])
    except ModuleNotFoundError as exc:
        if exc.name and exc.name.split(".")[0] == "PySide6":
            print(
                "error: the graphical interface needs PySide6; install it with: pip install 'x39ctl[gui]'",
                file=sys.stderr,
            )
            return 1
        raise


# --------------------------------------------------------------------------- #
# Parser
# --------------------------------------------------------------------------- #
def _add_profile(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "-p",
        "--profile",
        type=int,
        default=None,
        metavar="N",
        help="profile 0..4 (default: the active onboard profile)",
    )


def _add_json(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--json", action="store_true", help="print machine-readable JSON")


def build_parser() -> argparse.ArgumentParser:
    """Create the argument parser (also used by tests)."""
    parser = argparse.ArgumentParser(
        prog="x39ctl",
        description="Unofficial control tool for the Redragon / E-YOOSO X-39 PRO gaming mouse.",
        epilog="Install hardware support with: pip install 'x39ctl[hardware]'",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("-v", "--verbose", action="count", default=0, help="increase log verbosity")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="read the device but log configuration writes instead of sending them",
    )
    sub = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")

    p_info = sub.add_parser("info", help="show device, DPI and lighting state")
    _add_json(p_info)
    p_info.set_defaults(func=_cmd_info)

    p_devices = sub.add_parser("devices", help="list matching HID interfaces")
    _add_json(p_devices)
    p_devices.set_defaults(func=_cmd_devices)

    # -- dpi --------------------------------------------------------------
    dpi = sub.add_parser("dpi", help="DPI stages")
    dpi_sub = dpi.add_subparsers(dest="dpi_command", required=True, metavar="ACTION")

    p = dpi_sub.add_parser("list", help="show all DPI stages")
    _add_profile(p)
    _add_json(p)
    p.set_defaults(func=_cmd_dpi_list)

    p = dpi_sub.add_parser("get", help="show one DPI stage")
    p.add_argument("stage", type=int)
    _add_profile(p)
    _add_json(p)
    p.set_defaults(func=_cmd_dpi_get)

    p = dpi_sub.add_parser("set", help="configure a DPI stage")
    p.add_argument("stage", type=int)
    p.add_argument("x", type=int, help="X DPI (50..32000)")
    p.add_argument("y", type=int, nargs="?", help="Y DPI (default: same as X)")
    p.add_argument("--no-link", action="store_true", help="do not set the link flag")
    _add_profile(p)
    p.set_defaults(func=_cmd_dpi_set)

    p = dpi_sub.add_parser("stage", help="get or set the active DPI stage")
    p.add_argument("stage", type=int, nargs="?")
    _add_profile(p)
    p.set_defaults(func=_cmd_dpi_stage)

    p = dpi_sub.add_parser("backup", help="save the current DPI block")
    _add_profile(p)
    p.set_defaults(func=_cmd_dpi_backup)

    p = dpi_sub.add_parser("restore", help="restore a DPI block from a .bin or .json file")
    p.add_argument("file")
    _add_profile(p)
    p.set_defaults(func=_cmd_dpi_restore)

    # -- led --------------------------------------------------------------
    led = sub.add_parser("led", help="RGB lighting")
    led_sub = led.add_subparsers(dest="led_command", required=True, metavar="ACTION")

    p = led_sub.add_parser("list", help="show lighting of all profiles")
    _add_json(p)
    p.set_defaults(func=_cmd_led_list)

    p = led_sub.add_parser("get", help="show lighting of one profile")
    _add_profile(p)
    _add_json(p)
    p.set_defaults(func=_cmd_led_get)

    p = led_sub.add_parser("set", help="set mode, colour, brightness and/or speed")
    p.add_argument("mode", help="breathing, rainbow, static, flash, off, mode3..mode8 or 0..8")
    p.add_argument("color", nargs="?", help="colour (#RRGGBB, r,g,b or a name)")
    p.add_argument("-b", "--brightness", type=int, help="0..9 (9 = maximum)")
    p.add_argument("-s", "--speed", type=int, help="0..9")
    _add_profile(p)
    p.set_defaults(func=_cmd_led_set)

    p = led_sub.add_parser("mode", help="change only the effect")
    p.add_argument("mode")
    _add_profile(p)
    p.set_defaults(func=_cmd_led_mode)

    p = led_sub.add_parser("color", help="change only the colour")
    p.add_argument("color")
    _add_profile(p)
    p.set_defaults(func=_cmd_led_color)

    p = led_sub.add_parser("brightness", help="change only the brightness")
    p.add_argument("value", type=int)
    _add_profile(p)
    p.set_defaults(func=_cmd_led_brightness)

    p = led_sub.add_parser("speed", help="change only the effect speed")
    p.add_argument("value", type=int)
    _add_profile(p)
    p.set_defaults(func=_cmd_led_speed)

    p = led_sub.add_parser("off", help="turn lighting off")
    _add_profile(p)
    p.set_defaults(func=_cmd_led_off)

    p = led_sub.add_parser("on", help="turn on a constant colour")
    p.add_argument("color", nargs="?", default="white")
    _add_profile(p)
    p.set_defaults(func=_cmd_led_on)

    p = led_sub.add_parser("palette", help="give each profile its own colour")
    p.add_argument("colors", nargs="+", metavar="COLOR")
    p.set_defaults(func=_cmd_led_palette)

    p = led_sub.add_parser("cycle", help="software colour cycle (experimental)")
    p.add_argument("seconds", type=float, nargs="?", default=10.0)
    p.add_argument("--step", type=float, default=0.12)
    _add_profile(p)
    p.set_defaults(func=_cmd_led_cycle)

    p = led_sub.add_parser("backup", help="save all LED records")
    _add_profile(p)
    p.set_defaults(func=_cmd_led_backup)

    p = led_sub.add_parser("restore", help="restore LED records from a backup")
    p.add_argument("file")
    _add_profile(p)
    p.set_defaults(func=_cmd_led_restore)

    # -- preset -----------------------------------------------------------
    preset = sub.add_parser("preset", help="full-device JSON presets")
    preset_sub = preset.add_subparsers(dest="preset_command", required=True, metavar="ACTION")

    p = preset_sub.add_parser("save", help="snapshot all profiles to a JSON file")
    p.add_argument("file")
    p.set_defaults(func=_cmd_preset_save)

    p = preset_sub.add_parser("apply", help="apply a JSON preset")
    p.add_argument("file")
    p.set_defaults(func=_cmd_preset_apply)

    p = preset_sub.add_parser("show", help="validate and print a preset")
    p.add_argument("file")
    p.set_defaults(func=_cmd_preset_show)

    # -- macro ------------------------------------------------------------
    macro = sub.add_parser("macro", help="hardware macros and button bindings")
    macro_sub = macro.add_subparsers(dest="macro_command", required=True, metavar="ACTION")

    p = macro_sub.add_parser("list", help="show all macro slots and button bindings")
    _add_json(p)
    p.set_defaults(func=_cmd_macro_list)

    p = macro_sub.add_parser("show", help="show the events stored in one macro slot")
    p.add_argument("slot", type=int, help="macro slot 1..20")
    p.add_argument("--raw", action="store_true", help="also print the raw 200-byte payload")
    _add_json(p)
    p.set_defaults(func=_cmd_macro_show)

    p = macro_sub.add_parser(
        "set",
        help="program a macro slot with MAP:LO:HI event triples (or an MSMACRO file)",
    )
    p.add_argument("slot", type=int, help="macro slot 1..20")
    p.add_argument(
        "events",
        nargs="*",
        metavar="MAP:LO:HI",
        help="3-byte event triple in decimal or 0x hex, e.g. 1:1:0 or 132:40:0",
    )
    p.add_argument("--from-msmacro", metavar="FILE", help="import events from a vendor .MSMACRO file")
    p.add_argument("--empty", action="store_true", help="store an empty macro (clears the events)")
    p.add_argument(
        "--bind",
        metavar="BUTTON",
        help="also bind a physical button to this slot: main:N/mN, side:N/sN, extra:N/eN "
        "or canonical ID (1..6 main, 7..18 side, 19..20 extra)",
    )
    p.add_argument("--loops", type=int, default=1, help="repeat count for --bind (1..255)")
    p.add_argument(
        "--apply",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="send the full Apply sequence so the mouse uses the macro (default: yes)",
    )
    _add_profile(p)
    _add_json(p)
    p.set_defaults(func=_cmd_macro_set)

    p = macro_sub.add_parser("clear", help="clear a macro slot")
    p.add_argument("slot", type=int, help="macro slot 1..20")
    p.add_argument(
        "--apply",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="send the full Apply sequence (default: yes)",
    )
    _add_json(p)
    p.set_defaults(func=_cmd_macro_clear)

    p = macro_sub.add_parser("bind", help="bind a physical button to a macro slot and apply")
    p.add_argument(
        "button",
        help="main:N/mN (m1 left, m2 right, m3 middle), side:N/sN (side 5 = s5, the button "
        "printed 5), extra:N/eN, or canonical ID 1..20 (1..6 main, 7..18 side, 19..20 extra)",
    )
    p.add_argument("slot", type=int, help="macro slot 1..20")
    p.add_argument("--loops", type=int, default=1, help="how many times to repeat the macro (1..255)")
    p.add_argument(
        "--apply",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="send the full Apply sequence (default: yes)",
    )
    _add_profile(p)
    _add_json(p)
    p.set_defaults(func=_cmd_macro_bind)

    p = macro_sub.add_parser("unbind", help="restore the factory function of a button and apply")
    p.add_argument("button", help="main:N/mN, side:N/sN, extra:N/eN or canonical ID 1..20")
    p.add_argument(
        "--apply",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="send the full Apply sequence (default: yes)",
    )
    _add_profile(p)
    _add_json(p)
    p.set_defaults(func=_cmd_macro_unbind)

    p = macro_sub.add_parser("apply", help="re-send maps, lighting and macros like the vendor Apply button")
    _add_json(p)
    p.set_defaults(func=_cmd_macro_apply)

    p = macro_sub.add_parser("backup", help="save all button maps and macro slots to a JSON backup")
    p.set_defaults(func=_cmd_macro_backup)

    p = macro_sub.add_parser("restore", help="restore button maps and macro slots from a backup")
    p.add_argument("file")
    p.add_argument(
        "--apply",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="send the full Apply sequence (default: yes)",
    )
    _add_json(p)
    p.set_defaults(func=_cmd_macro_restore)

    # -- gui --------------------------------------------------------------
    p_gui = sub.add_parser("gui", help="launch the PySide6 graphical interface (needs the 'gui' extra)")
    p_gui.set_defaults(func=_cmd_gui)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point."""
    parser = build_parser()
    args = parser.parse_args(argv)

    level = logging.WARNING
    if args.verbose == 1:
        level = logging.INFO
    elif args.verbose >= 2:
        level = logging.DEBUG
    logging.basicConfig(level=level, format="%(levelname)s %(name)s: %(message)s")

    try:
        result = int(args.func(args))
    except (X39Error, ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    if args.dry_run and args.command != "gui":
        print("dry run: configuration writes were not sent", file=sys.stderr)
    return result
