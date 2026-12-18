# Changelog

All notable changes to this project are documented here.
The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and this
project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.3.0] - 2026-12-18

### Added

- Hardware macros: read/write all 20 macro slots (report `04`, 1024-byte packets), raw
  3-byte `MAP:LO:HI` event triples, vendor `06 01 00` framing handled automatically.
- Vendor `.MSMACRO` import (`x39ctl macro set --from-msmacro FILE`, `load_msmacro()`).
- Per-profile button maps: read-modify-write of the six physical button entries; bind any
  button to a macro slot with a repeat count and restore the factory function on unbind.
- Full vendor Apply sequence (system + lighting readback, five maps, commits, used macro
  slots) used by `bind`, `unbind`, `apply` and `restore`.
- `x39ctl macro` CLI (`list`, `show`, `set`, `clear`, `bind`, `unbind`, `apply`, `backup`,
  `restore`) with `--json`, `--dry-run`, `--apply/--no-apply` and `-p/--profile`.
- Python API: `mouse.macros` (`MacroController`), `MacroEvent`, `MacroBlock`, `ButtonMap`,
  `ButtonBinding`, `MacroBinding`, `MacroInfo`, `macro_slot_address`, `parse_msmacro`.
- JSON backups of button maps and macro slots (`macro backup` / `macro restore`).
- GUI page **Macros & buttons**: 20-slot table, event editor, `.MSMACRO` import, button
  binding with repeat count, factory restore, apply and backup.
- Safety guard: binding the left button never writes the known-bad `0x82` value; maps are
  read back and only the selected entry changes.

### Changed

- `docs/protocol.md` documents report `04` reads/writes, button map layout, macro slot
  addresses, event framing and the rebuilt Apply sequence.
- GUI now has six tabs; Presets & backups and Settings & about moved one position right.

### Planned

- Poll rate control (125/250/500/1000 Hz).
- Remaining button functions (keyboard/media keys) beyond macro bindings.
- Per-application profile switching.
- System tray and packaged installers.

## [0.2.0] - 2026-12-18

### Added

- Optional PySide6 desktop app (`x39ctl gui`, `x39ctl-gui`, or `python -m x39ctl gui`;
  install with `pip install "x39ctl[gui]"`): Overview, DPI stages editor, Lighting editor
  with animated preview and per-profile drafts, Presets & backups manager, Settings & about.
- Dark theme, connection and busy indicators, success/error banners, dry-run switch.
- `gui` CLI subcommand and `x39ctl-gui` entry point, with a friendly hint when PySide6 is
  not installed.
- Headless GUI tests (`QT_QPA_PLATFORM=offscreen`) and a dedicated `gui` CI job.
- Screenshots in `docs/assets/`.

### Fixed

- Active DPI stage is now encoded as the 0-based index expected by the firmware (`stage - 1`).
  Selecting stage 5 used to write `5` to the wire, which made the mouse stop responding.
  The Python API and CLI stay 1-based (`1..5`), out-of-range values are rejected, and
  `DpiBlock.parse()` reports `None` for corrupt wire values.
- `DpiController.restore()` and preset restore now encode the active stage before writing.

### Changed

- DPI protocol documentation and tests updated for the 0-based wire format.
- CI actions updated (checkout v7, setup-python v7, upload-artifact v7, download-artifact v8).

## [0.1.0] - 2026-12-18

### Added

- Initial public release.
- HID transport with configuration-mode handling, commits, retries and read-back verification.
- DPI control: read/write all five stages, independent X/Y, active-stage selection, restore.
- RGB control: breathing, rainbow, static, flash, off, plus experimental firmware effects
  (`mode3`–`mode8`, `static_dim`); palette and software colour cycle.
- Per-profile lighting and full-device JSON presets (DPI + LED for all five profiles).
- Timestamped backups, `--dry-run`, `--json` output.
- CLI (`x39ctl`) and Python API (`Mouse`, controllers).
- Protocol documentation and Linux udev instructions.
- Unit tests with an in-memory fake transport; CI on Linux, Windows and macOS.

[Unreleased]: https://github.com/DeoMatiz/x39ctl/compare/v0.3.0...HEAD
[0.3.0]: https://github.com/DeoMatiz/x39ctl/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/DeoMatiz/x39ctl/releases/tag/v0.2.0
[0.1.0]: https://github.com/DeoMatiz/x39ctl/releases/tag/v0.1.0