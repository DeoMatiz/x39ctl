# Changelog

All notable changes to this project are documented here.
The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and this
project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Planned

- Poll rate control (125/250/500/1000 Hz).
- Button remapping.
- Macro upload.
- GUI application.
- Per-application profile switching.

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

[Unreleased]: https://github.com/DeoMatiz/x39ctl/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/DeoMatiz/x39ctl/releases/tag/v0.1.0