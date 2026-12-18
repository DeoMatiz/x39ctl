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

## Errors

All library errors derive from `x39ctl.X39Error`:

- `DeviceNotFoundError` — no matching HID interface or missing `hidapi`;
- `ProtocolError` — malformed or stale response;
- `VerificationError` — a write did not read back as expected;
- `BackupError` — a backup could not be written or read;
- `PresetError` — a preset is malformed or has an unsupported schema.

The CLI prints these as `error: ...` and exits with status 1.