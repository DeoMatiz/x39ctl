# Changelog

All notable changes to this project are documented here.
The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and this
project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- New start screen **Сенсор и DPI** (`page_sensor.py`): a live photo view of the mouse, five
  DPI stage buttons, a logarithmic 50–32000 DPI slider with a spin box, Apply / Reset actions
  and a placeholder for the upcoming polling-rate control. The full stage editor is one click
  away behind **Раздельные X / Y…**.
- `DeviceView`: top/side photo view of the X-39 PRO with clickable hotspots for all 20 buttons.
  It is used on the new start screen and above the button table on the **Кнопки** page.
- Animated GUI chrome: collapsible rail sidebar, custom-painted `PopupDropdown`, `ActionButton`
  that morphs into a spinner and a success check mark, and sliding highlight grids.
- The GUI is translated to Russian: navigation, Overview, DPI, Lighting, Macros & buttons,
  Presets & backups, Settings, macro block dialogs, banners, tooltips and error messages.
- GUI mouse render: a top-down `MouseView` of the X-39 PRO with all 20 button regions, live
  lighting glow, hover tooltips and click-through to the matching macro binding. It is the
  centrepiece of the Overview hero card and the live preview on the Lighting page.
- DPI page **Stage map** card with the profile's sensitivity curve next to the stage editor.
- `ActionButton` (progress and in-place success confirmation) for Apply lighting, Apply
  changes and Save macro; `ToggleSwitch` for the dry-run option.
- Reduced-motion switch for GUI animations (`X39CTL_REDUCED_MOTION=1` or the Qt app property
  `reducedMotion`).
- Real-time background polling in the GUI (every 1.5 s while the window is visible and idle):
  external changes to the active profile, DPI stage or lighting appear automatically. Polls
  are silent (no busy indicator), never overlap other tasks, keep unsaved DPI and lighting
  edits, and reconnect on their own when the mouse is plugged back in.
- Block-based macro editor on the **Macros & buttons** page, modelled on the vendor tool but
  without its keyboard-or-mouse limitation: a macro can mix mouse buttons (click with an
  optional hold delay, hold down only, release only), ordinary USB HID keyboard keys, relative
  cursor moves (-128..127 px per axis) and delays (10 ms steps, up to 655.35 s) in any order.
  Double-click or Enter edits a block, Delete removes it, drag or Up/Down reorders. Every block
  dialog shows a live preview of the events it will emit. Blocks stay in sync with the raw
  `MAP:LO:HI` text, which is still available behind the **Raw events** toggle for byte-exact
  control. New `macro_blocks.py` holds the encoding helpers and `gui/macro_widgets.py` the
  painted block list and dialogs.
- Keyboard reordering in the macro block list: `Ctrl+Up` / `Ctrl+Down` move the selected
  block, matching the Up/Down buttons.

### Changed

- Refreshed GUI screenshots: new `docs/assets/gui-sensor.png` (the start screen) and updated
  `gui-overview.png`, `gui-lighting.png` and `gui-macros.png` in the Russian UI with the teal
  palette; README and README.ru describe the new pages, tab names and photo view.
- The **Кнопки** page now fits the default 1280×820 window: the block shortcut hint and the
  **Сохранить и назначить** action moved to their own rows, the button table sizes its name
  column to content, and pages show a horizontal scrollbar only when the content really needs it.
- GUI palette refreshed to neutral dark surfaces (`#0D0F13` page, `#14171D` / `#171A21`
  panels and cards) with a teal-mint accent (`#27D3A8`); the start window is 1280×820 and opens
  on the new sensor screen.
- New GUI palette: neutral graphite-gray surfaces (`#07080D` page, `#101118` / `#15161F`
  panels and cards) with warm off-white text (`#F4F0E8`) and a soft lavender accent
  (`#B7A4FF`) replacing the navy-blue theme. Painted mouse render, macro block list, Overview
  profile dots, switches and hint colours follow the same tokens; the quick-pick LED colour
  swatches are unchanged.
- Accessibility and contrast pass on the GUI theme: secondary text (`DIM`) is brighter, keyboard
  focus is visible again with a 2px accent ring on buttons, inputs and segmented controls, and
  the stylesheet now covers `QPlainTextEdit`, `QDoubleSpinBox` and list widgets. Recurring
  colours moved into named tokens in `theme.py`.
- DPI page: untouched stages no longer repeat "Saved", the status summary is sentence case,
  empty rows show a plain dash instead of "- DPI", and the stage note is shorter.
- Lighting page: **Revert** only appears when there are edits to discard, an invalid hex colour
  shows an inline hint, and unavailable profiles use the theme's neutral swatch.
- Presets page shows a soft empty-state card when the backup folder has no backups yet.
- About page: keyboard shortcuts card, bullets with a hanging indent, and the version label uses
  a theme role instead of an inline stylesheet.
- GUI navigation and feedback polish: the sidebar **Refresh** is now a quiet secondary button
  with a painted icon, pages fade in gently (skipped with reduced motion), and the info banner
  uses painted status icons with a short fade-in. New keyboard shortcuts: `Ctrl+R`/`F5`
  refresh, `Ctrl+1`…`Ctrl+6` switch pages and `Ctrl+S` saves the open macro; all are listed on
  the Settings & about page.
- Macros page keeps unsaved edits as in-memory drafts per profile and button: switching to
  another button or profile and back restores the blocks and repeat count, and the button
  table marks pending drafts in amber (`Unsaved · N events`). Drafts are never written to the
  mouse until **Save & assign**; invalid raw text is still discarded on switching and drafts
  are cleared on disconnect.
- GUI restyle around the existing dark palette and single `#5B8CFF` accent: hero card with
  profile dots and 2×2 stat tiles on Overview, grouped sidebar navigation (`DEVICE`/`TOOLS`)
  with glyph icons, segmented effect picker, thicker gradient sliders and rounded cards.
- Overview, DPI, Lighting, Macros and About layouts rearranged so primary actions sit in the
  page header and summaries sit next to the controls they describe.
- Removed the **Reload** button from the DPI page header; background polling keeps the page
  in sync with the mouse.
- Refreshed `docs/assets/gui-overview.png`, `docs/assets/gui-lighting.png` and
  `docs/assets/gui-macros.png` to match the current macros table, unsaved-draft markers,
  sidebar and focus styling.
- Macro page: the slot table uses a denser font so slot summaries are no longer cut off, and
  the button-binding status moved into the card heading to keep the page within one screen.
- **Macros & buttons** is now button-first. The raw 20-slot table and the separate binding card
  are gone: the page lists the 20 physical buttons with their current action, and selecting a
  button loads its macro into the block editor. **Save & assign** stores the blocks, picks a
  free hardware macro cell automatically (reusing the button's existing cell when it has one,
  never overwriting a cell that is still in use) and binds the button with its repeat count in
  one action. **Restore factory function** unbinds the button and clears the cell only when no
  other button still references it; if all 20 cells are occupied the page explains how to free
  one. Hardware slots remain an implementation detail of the firmware and the CLI/API.
- Macros page clarity pass: the button table shows short button names ("Main 4") with the
  full description in the tooltip and a "Currently does" column where macro bindings are
  highlighted against factory functions; the editor header uses a colour-coded status tag
  ("No macro yet", "New · N events", "Unsaved · N events", "N events", "Empty macro",
  "Invalid raw text", "No device"), **Save & assign** confirms with "Saved & assigned", and
  the header and hint copy were shortened.

### Fixed

- Factory button names are now the confirmed ones: `99 81 03 0a` is the **Fire key**
  (main 4), `8A`/`89` are **DPI +**/**DPI −** (main 5/6), `8B`/`8C` are **Scroll Up**/**Scroll
  Down** (extra 1/2) and `8D` is **Profile Switch**, shown in the button table, macro status
  and mouse-render tooltips instead of "DPI function" / "function 8A" placeholders.
- Button captions with `&` no longer turn into keyboard mnemonics: `Save & assign`, the
  sidebar titles and lighting effect buttons show a literal `&` again.
- Macro events are now decoded with the vendor's real semantics: Map 6 is a **delay** of
  `10 * ((data_hi << 8) | data_lo)` ms, so `06 01 00` is a 10 ms wait, not a separator or a
  keyboard event. Only the vendor's automatic 4-event/final `06 01 00` delays are hidden on
  read; any explicit Map-6 delay (including the trailing 10 ms pause of the user macro
  `mace`) is kept and written back byte-for-byte instead of being re-chunked. Event hints
  now label Map 129/1 as mouse button down/up, Map 2 as mouse move and Map 132/4 as
  keyboard key down/up.
- GUI background polling no longer makes the left mouse button miss clicks. The X-39 PRO
  ignores ordinary mouse input while it is busy with vendor configuration reports, and the
  1.5 s poll entered configuration mode for ~0.5 s each time. Polls are now skipped while the
  mouse or keyboard was active in the last 1.2 s (Windows idle probe) and a live read takes
  one short configuration session (~0.25 s) that only fetches the active profile, its LED
  record and its DPI block. Active use of the mouse no longer triggers configuration traffic.

## [0.3.1] - 2026-12-19

### Fixed

- Physical button addressing now covers the whole map: the old `1..6` model edited only the
  six main entries, so binding "button 5" overwrote the `8A` DPI/extra main entry and killed
  DPI switching while the side button printed `5` kept emitting keyboard `5`. Side buttons
  are now `side:1..12` (canonical IDs `7..18`), extra buttons `extra:1..2` (`19..20`), and
  main `main:1..6` (`1..6`); `s5` reaches the printed-`5` side entry at payload offset 106.
- Extra button entries use the correct map offsets `154`/`158` instead of `150`.
- Macro serialization matches the vendor framing: `06 01 00` after every four events and a
  final `06 01 00` trailer (two trailers when the length is a multiple of four).
- Automatic backups taken back-to-back no longer overwrite each other when Windows reports
  the same timestamp; the filename gets a numeric suffix instead.

## [0.3.0] - 2026-12-18

### Added

- Hardware macros: read/write all 20 macro slots (report `04`, 1024-byte packets), raw
  3-byte `MAP:LO:HI` event triples, vendor `06 01 00` framing handled automatically.
- Vendor `.MSMACRO` import (`x39ctl macro set --from-msmacro FILE`, `load_msmacro()`).
- Per-profile button maps: read-modify-write of every physical button entry (6 main, 12 side
  keypad buttons, 2 extra); bind any button to a macro slot with a repeat count and restore
  that button's factory function on unbind. Buttons are addressed by `main:N`/`side:N`/`extra:N`
  tokens or canonical IDs `1..20`.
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

[Unreleased]: https://github.com/DeoMatiz/x39ctl/compare/v0.3.1...HEAD
[0.3.1]: https://github.com/DeoMatiz/x39ctl/compare/v0.3.0...v0.3.1
[0.3.0]: https://github.com/DeoMatiz/x39ctl/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/DeoMatiz/x39ctl/releases/tag/v0.2.0
[0.1.0]: https://github.com/DeoMatiz/x39ctl/releases/tag/v0.1.0