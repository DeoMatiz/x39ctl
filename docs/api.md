# Python API

```python
from x39ctl import Mouse
```

`Mouse` is a context manager. Opening selects the vendor interface automatically; pass
`path=` to choose a specific HID interface, `dry_run=True` to log writes without sending
them, or `backup_dir=` to change where automatic backups are written.

## Device

```python
with Mouse() as mouse:
    info = mouse.info
    print(info.product, info.serial)
    print(mouse.active_profile)

    for interface in Mouse.enumerate():
        print(interface.usage_page, interface.path)
```

## DPI

```python
with Mouse() as mouse:
    dpi = mouse.dpi

    dpi.set_active_stage(3)
    dpi.set_stage(1, 200)
    dpi.set_stage(5, 16000)
    dpi.set_stage(2, 800, 1600)  # independent X/Y

    info = dpi.get_all()  # active profile
    print(info.active_stage)
    for stage in info.stages:
        print(stage.stage, stage.x_dpi, stage.y_dpi, stage.link)

    block = dpi.read_block()
    dpi.restore(block)

    path = dpi.backup()  # ~/.x39ctl/backups/...
```

Values are validated: 50..16000 in steps of 50, 16100..32000 in steps of 100. Passing
`verify=False` skips the read-back check (not recommended), `backup=False` skips the
automatic backup.

Stages are numbered `1..5` in the API. The firmware stores the active stage as a 0-based
index `0..4`, so `set_active_stage()` and `restore()` convert the value before writing and
reject anything outside `1..5`. Raw blocks returned by `read_block()` keep the raw 0-based
byte; `DpiBlock.parse()` converts it back to `1..5` (or `None` if the stored byte is invalid).

## Lighting

```python
with Mouse() as mouse:
    led = mouse.led

    led.set(mode="breathing", color="#FF6600", brightness=7, speed=5)
    led.set(color="blue")  # mode/brightness/speed preserved
    led.set(mode="static_dim", color="cyan", brightness=3)  # experimental

    state = led.get()
    print(state.mode, state.color, state.brightness, state.speed)

    led.off()
    led.on("lime")  # constant colour
    led.palette(["red", "green", "blue", "yellow", "magenta"])
    led.cycle(seconds=10)  # software colour cycle

    led.restore(path="led-backup.json")
```

Modes: `breathing`, `rainbow`, `static`, `flash`, `off`, `mode3`, `mode4`, `mode5`,
`mode8`, `static_dim`, or indices `0..8`.

## Macros and buttons

```python
from x39ctl import MacroEvent, load_msmacro

with Mouse() as mouse:
    macros = mouse.macros

    info = macros.get_all()  # active profile, 5 maps, 20 slots
    print(info.button_map(1).binding_at("s5").label)  # "key 5" at the factory

    events = [MacroEvent(1, 1, 0), MacroEvent(1, 1, 1)]  # map, data_lo, data_hi
    macros.set_slot(3, events)  # writes slot 3 and verifies the read-back
    macros.clear_slot(3)
    macros.bind("s5", 3, loops=2)  # the side button printed 5 runs slot 3 twice
    macros.unbind("s5")  # restore the factory function of that side button

    macros.apply()  # re-send the vendor Apply sequence
    path = macros.backup()  # JSON with all maps and slots
    macros.restore(path)

    imported = load_msmacro("combo.MSMACRO")  # vendor .MSMACRO file -> events
```

Slots are `1..20`. Every physical button entry of a map can be addressed with a canonical
ID or a token (see `parse_button()`):

| Canonical ID | Token | Physical button |
|---|---|---|
| `1..6` | `main:1`/`m1` … `main:6`/`m6` | main buttons: 1 Left click, 2 Right click, 3 Middle click, 4 Fire key, 5 DPI +, 6 DPI − |
| `7..18` | `side:1`/`s1` … `side:12`/`s12` | side keypad buttons printed `1..9, 0, +, -` |
| `19..20` | `extra:1`/`e1`, `extra:2`/`e2` | extra buttons: Scroll Up (`8B`) / Scroll Down (`8C`) |

`parse_button("s5")` returns a `ButtonRef(id=11, group="side", number=5, offset=106)`; its
`.name` is `"side 5"` and `.short` is `"s5"`. Main button 5 (`"m5"`, canonical ID 5) is a
different entry at offset 82 (factory `8A 00 00 00`, the DPI + button) and must
not be used to reach the side button printed `5`. `unbind()` restores the factory entry of
the exact physical button addressed.

Events are raw 3-byte triples `(map, data_lo, data_hi)`; the wire encoding of logical key
names is not confirmed, so the raw triples and the vendor `.MSMACRO` importer are the stable
interfaces. A slot read as all-`0xFF` was never programmed and is reported as empty.

`bind()` and `unbind()` send the full Apply sequence by default (`apply=True`) so the new
binding is active immediately; pass `apply=False` to write only the map. `set_slot()` and
`clear_slot()` write only the slot unless `apply=True` is passed. Every write is backed up
first (`backup=False` to skip) and verified by reading it back (`verify=False` to skip);
mismatches raise `VerificationError`.

`MacroInfo` exposes `active_profile`, `maps` (five `ButtonMap` objects), `slots` (twenty
`MacroBlock` objects), `button_map(profile)`, `slot(slot)`, `slot_usage()` and `to_dict()`.
`ButtonMap.bindings` lists all twenty physical buttons; each `ButtonBinding` exposes
`button` (canonical ID), `button_name` (`"side 5"`), `short` (`"s5"`), `label`,
`is_default`, `kind`, `raw`, `slot` and `loops`. `slot_usage()` maps a slot to
`(profile, button_id)` pairs; `to_dict()` adds `button_name`/`button_short` to each
`used_by` entry.

## Presets

```python
from x39ctl import Mouse, snapshot, save, load, apply

with Mouse() as mouse:
    preset = snapshot(mouse)
    save(preset, "my-mouse.json")

with Mouse() as mouse:
    apply(mouse, load("my-mouse.json"))
```

A preset contains the raw 32-byte DPI block and the raw 7-byte LED record for every profile,
plus device metadata and the active profile index. Applying a preset writes all five
profiles and verifies each write.

## GUI

The optional PySide6 desktop app is built on the same public API. Launch it with
`x39ctl gui` / `x39ctl-gui`, or from Python:

```python
from x39ctl.gui import main

raise SystemExit(main())  # add ["--dry-run"] to start in read-only mode
```

`x39ctl.gui.app.main()` accepts `--dry-run` and `--version`. The window is constructed as
`MainWindow(service, backup_dir=..., dry_run=..., auto_refresh=True, poll_interval_ms=1500)`,
where `service` is a `x39ctl.gui.service.DeviceService` that serialises all HID work on one
worker thread. While the window is visible and idle, it polls the mouse in the background
(DPI and lighting, reusing the last macro read) and merges changes without discarding
unsaved edits. Pass `poll_interval_ms=0` to disable polling.

## Errors

All library errors derive from `x39ctl.X39Error`:

- `DeviceNotFoundError` — no matching HID interface or missing `hidapi`;
- `ProtocolError` — malformed or stale response;
- `VerificationError` — a write did not read back as expected;
- `BackupError` — a backup could not be written or read;
- `PresetError` — a preset is malformed or has an unsupported schema.

The CLI prints these as `error: ...` and exits with status 1.