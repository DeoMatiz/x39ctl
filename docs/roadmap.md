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

## 0.2 — done: desktop GUI + active-stage fix

- [x] PySide6 desktop app with Overview, DPI stages, Lighting, Presets & backups and
      Settings & about pages.
- [x] Per-profile lighting drafts, animated preview, dry-run switch, live status indicators.
- [x] Headless GUI tests and a dedicated CI job.
- [x] Fix active DPI stage encoding (0-based wire index; stage 5 no longer freezes the mouse).
- [ ] System tray, profile switching from the tray, packaged installers (PyInstaller).
- [ ] GUI polish: keyboard shortcuts, window state persistence.

## 0.3 — current: hardware macros and button bindings

- [x] Decode report `04`: 175-byte profile button maps and 20 × 200-byte macro slots
      (`0x0478 + 0xC8*slot`).
- [x] Raw 3-byte `MAP:LO:HI` event editor model with vendor Map-6 delay semantics
      (`10 * (HI:LO)` ms, `06 01 00` = 10 ms), 4-event auto-delay groups and raw-mode
      byte-exact round-trip.
- [x] Vendor `.MSMACRO` import; JSON backup/restore of all maps and slots.
- [x] Bind any physical button (6 main, 12 side, 2 extra entries; `mN`/`sN`/`eN` tokens) to
      a macro slot with a repeat count; unbind restores that button's factory entry; main
      left-button `0x82` guard.
- [x] Rebuild the full vendor Apply sequence (system/LED readback, five maps, commits,
      used macro slots) with read-back verification.
- [x] `x39ctl macro` CLI, `mouse.macros` Python API and the GUI **Macros & buttons** page.
- [ ] Named logical events (keyboard keys, delays, combos) — wire codes still being mapped;
      raw triples and `.MSMACRO` import work today.
- [ ] Non-macro button remapping (keyboard/media keys, DPI +/-, sniper, fire key, off).

## 0.4 — system settings

- [ ] Poll rate (125/250/500/1000 Hz), read and write.
- [ ] Scroll speed, scroll-is-page, double-click speed, pointer acceleration.
- [ ] Lift-off distance and angle snapping (registers still unknown).
- [ ] `x39ctl system` commands, preset fields and a GUI page.

The poll-rate packets are already documented in the research notes:
`02 F3 32 00 06 ...`, `02 F3 38 00 04 ...`, commit `0x08`.

## 0.5 — presets v2 and polish

- [ ] Include button maps and macro slots in presets (schema 2).
- [ ] Poll rate, system and button settings in presets.
- [ ] Finalize logical macro events once key/delay encodings are confirmed.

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