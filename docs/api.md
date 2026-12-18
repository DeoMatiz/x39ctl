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

    info = macros.get_all()          # active profile, 5 maps, 20 slots
    print(info.button_map(1).binding_at(5).label)

    events = [MacroEvent(1, 1, 0), MacroEvent(1, 1, 1)]   # map, data_lo, data_hi
    macros.set_slot(3, events)        # writes slot 3 and verifies the read-back
    macros.clear_slot(3)
    macros.bind(5, 3, loops=2)        # profile button 5 runs slot 3 twice, then applies
    macros.unbind(5)                  # restore the factory function of button 5

    macros.apply()                    # re-send the vendor Apply sequence
    path = macros.backup()            # JSON with all maps and slots
    macros.restore(path)

    imported = load_msmacro("combo.MSMACRO")   # vendor .MSMACRO file -> events
```

Slots are `1..20`, buttons `1..6` (1 = left click, 2 = right, 3 = middle). Events are raw
3-byte triples `(map, data_lo, data_hi)`; the wire encoding of logical key names is not
confirmed, so the raw triples and the vendor `.MSMACRO` importer are the stable interfaces.
A slot read as all-`0xFF` was never programmed and is reported as empty.

`bind()` and `unbind()` send the full Apply sequence by default (`apply=True`) so the new
binding is active immediately; pass `apply=False` to write only the map. `set_slot()` and
`clear_slot()` write only the slot unless `apply=True` is passed. Every write is backed up
first (`backup=False` to skip) and verified by reading it back (`verify=False` to skip);
mismatches raise `VerificationError`.

`MacroInfo` exposes `active_profile`, `maps` (five `ButtonMap` objects), `slots` (twenty
`MacroBlock` objects), `button_map(profile)`, `slot(slot)`, `slot_usage()` and `to_dict()`.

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
`MainWindow(service, backup_dir=..., dry_run=..., auto_refresh=True)`, where `service` is a
`x39ctl.gui.service.DeviceService` that serialises all HID work on one worker thread.

## Errors

All library errors derive from `x39ctl.X39Error`:

- `DeviceNotFoundError` — no matching HID interface or missing `hidapi`;
- `ProtocolError` — malformed or stale response;
- `VerificationError` — a write did not read back as expected;
- `BackupError` — a backup could not be written or read;
- `PresetError` — a preset is malformed or has an unsupported schema.

The CLI prints these as `error: ...` and exits with status 1.