# Roadmap

The project aims to become a small, dependable replacement for the vendor configuration tool
on Windows, Linux and macOS.

## 0.1 — done

- [x] HID transport, configuration mode, commits, retries, verification.
- [x] DPI stages, active stage, independent X/Y, restore.
- [x] Per-profile lighting, five standard effects, experimental firmware effects.
- [x] Full-device JSON presets.
- [x] CLI and Python API.
- [x] Unit tests, CI, documentation.

## 0.2 — current: desktop GUI + active-stage fix

- [x] PySide6 desktop app with Overview, DPI stages, Lighting, Presets & backups and
      Settings & about pages.
- [x] Per-profile lighting drafts, animated preview, dry-run switch, live status indicators.
- [x] Headless GUI tests and a dedicated CI job.
- [x] Fix active DPI stage encoding (0-based wire index; stage 5 no longer freezes the mouse).
- [ ] System tray, profile switching from the tray, packaged installers (PyInstaller).
- [ ] GUI polish: keyboard shortcuts, window state persistence.

## 0.3 — system settings

- [ ] Poll rate (125/250/500/1000 Hz), read and write.
- [ ] Scroll speed, scroll-is-page, double-click speed, pointer acceleration.
- [ ] Lift-off distance and angle snapping (registers still unknown).
- [ ] `x39ctl system` commands, preset fields and a GUI page.

The poll-rate packets are already documented in the research notes:
`02 F3 32 00 06 ...`, `02 F3 38 00 04 ...`, commit `0x08`.

## 0.4 — buttons

- [ ] Read the 256-byte button map (`04 F2`/`04 F3`).
- [ ] Decode the 57-entry function table.
- [ ] Remap buttons to keyboard keys, media/browser keys, DPI +/-, LED mode, sniper, fire key,
      or "off".
- [ ] Restore and validate button maps.

## 0.5 — macros

- [ ] Decode the macro upload format (report `04`, addresses `0x478 + 0xC8*index`).
- [ ] Macro editor model: key events, delays, repeats, combos.
- [ ] Upload/download macros and bind them to buttons.

## Beyond

- Per-application automatic profiles (foreground process → profile/DPI/LED).
- Global hotkeys and a transient "sniper" mode.
- Software effects: colour cycle, palette, time-of-day, audio/CPU reactive.
- OSD notification on DPI/profile changes.
- Import/export of community presets.
- Python plugin hooks around apply operations.

## Research backlog

- Full register map of the `0x00..0xAF` profile block.
- Semantics of the DPI `used`/`link` flags.
- Additional devices in the same family (different `Light` values).
- Firmware version differences and capability detection.

If you have a device that is not covered, please open an issue with the output of
`x39ctl devices` and, if possible, a capture of the vendor tool's feature reports.