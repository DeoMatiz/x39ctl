<p align="center">
  <img src="docs/assets/banner.svg" alt="x39ctl — control tool for the Redragon / E-YOOSO X-39 PRO" width="900">
</p>

<p align="center">
  <a href="https://www.python.org/downloads/"><img alt="Python 3.10+" src="https://img.shields.io/badge/python-3.10%2B-blue"></a>
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-green"></a>
  <a href="https://github.com/DeoMatiz/x39ctl/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/DeoMatiz/x39ctl/actions/workflows/ci.yml/badge.svg"></a>
  <img alt="Status: alpha" src="https://img.shields.io/badge/status-alpha-orange">
  <img alt="Platforms" src="https://img.shields.io/badge/platform-Windows%20%7C%20Linux%20%7C%20macOS-lightgrey">
</p>

# x39ctl

**Unofficial cross-platform control tool for the Redragon / E-YOOSO X-39 PRO gaming mouse.**
A small Python library, CLI and optional PySide6 desktop app that talk to the mouse directly
over HID — no vendor software, no bundled binaries, no Windows-only lock-in.

> This project is not affiliated with Redragon or E-YOOSO. It was built by reverse
> engineering the HID protocol for interoperability. Use it at your own risk.

<p align="center"><a href="README.ru.md">Русская версия</a></p>

---

## Features

| Feature | Status |
|---|---|
| Read/write all 5 DPI stages (50–32000 DPI, independent X/Y) | ✅ stable |
| Select the active DPI stage | ✅ stable |
| Read/write per-profile RGB lighting | ✅ stable |
| Effects: breathing, rainbow, static, flash, off | ✅ stable |
| Colour input: `#RRGGBB`, `#RGB`, `r,g,b`, names | ✅ stable |
| Experimental firmware effects (`mode3`–`mode8`, `static_dim`) | 🧪 experimental |
| Full-device JSON presets (DPI + lighting, all profiles) | ✅ stable |
| Automatic timestamped backups before writes | ✅ stable |
| Dry-run mode and read-back verification | ✅ stable |
| Software colour cycle / palette | ✅ extra |
| Hardware macros: 20 slots, block editor, raw events, `.MSMACRO` import | ✅ stable |
| Button bindings: any of 6 buttons → macro slot, loops, restore | ✅ stable |
| Desktop GUI (PySide6): overview, DPI, lighting, macros, presets & backups | ✅ stable |
| Poll rate and the remaining system settings | 🗺️ planned |
| System tray, packaged installers | 🗺️ planned |

Supported hardware: **Redragon X-39 PRO / E-YOOSO X-39 PRO** (VID `0x36B7`, PID `0xFD13`).
Other mice from the same family may work if they expose the vendor HID interface
`usage_page=0xFFA0, usage=1`.

## Install

The library itself is dependency-free; `hidapi` is only needed when talking to hardware.

```bash
# isolated CLI install
pipx install "x39ctl[hardware] @ git+https://github.com/DeoMatiz/x39ctl"

# or with pip
pip install "x39ctl[hardware] @ git+https://github.com/DeoMatiz/x39ctl"

# with the optional PySide6 desktop app
pip install "x39ctl[hardware,gui] @ git+https://github.com/DeoMatiz/x39ctl"

# development checkout
git clone https://github.com/DeoMatiz/x39ctl
cd x39ctl
python -m pip install -e ".[hardware,dev,gui]"
```

Linux users need a udev rule for non-root access: see [docs/linux.md](docs/linux.md).
Close the official vendor tool before using `x39ctl`: it keeps the device open and
may overwrite your settings.

## Quick start

```bash
x39ctl info                     # device, DPI stages and lighting at a glance
x39ctl dpi stage 3              # make DPI stage 3 active
x39ctl dpi set 1 200            # stage 1 = 200 DPI
x39ctl dpi set 5 16000          # stage 5 = 16000 DPI
x39ctl dpi set 2 800 1600       # asymmetric X/Y

x39ctl led mode breathing
x39ctl led color '#FF6600'
x39ctl led set breathing '#FF6600' -b 7 -s 5
x39ctl led off
x39ctl led on lime              # constant light off -> on
x39ctl led palette red green blue yellow magenta

x39ctl preset save my-mouse.json
x39ctl preset apply my-mouse.json

x39ctl macro list                          # slots and current button bindings
x39ctl macro set 3 1:1:0 1:1:1             # program slot 3 with two raw events
x39ctl macro bind s5 3 --loops 2           # the side button printed 5 runs slot 3 twice
x39ctl macro set 4 --from-msmacro combo.MSMACRO --bind s5
x39ctl macro unbind s5                     # restore that side button's factory function
x39ctl macro apply                         # re-send maps, lighting and macros
x39ctl macro backup                        # JSON with all maps and slots
```

Every map entry can be addressed by token: `main:1`/`m1` … `main:6`/`m6` (Left click,
Right click, Middle click, Fire key, DPI +, DPI −), `side:1`/`s1` … `side:12`/`s12` (buttons
printed `1..9`, `0`, `+`, `-`) and `extra:1`/`e1`, `extra:2`/`e2` (Scroll Up / Scroll Down).
Canonical IDs `1..20` work too (`7..18` are the side buttons, so `11` is the side button
printed `5`). The side button printed `5` is `s5` (`side:5`, payload offset 106) — **not**
main `5` (`m5`), which is the separate `8A` entry (DPI +) that must stay intact.
See [docs/protocol.md](docs/protocol.md#profile-maps).

`x39ctl --dry-run <command>` reads the device but only logs writes. `--json` is available
on `info`, `dpi list/get`, `led list/get`, `preset show` and every `macro` subcommand for
scripting.

Sample output:

```text
$ x39ctl info
Device : USB Gaming Mouse
VID/PID: 0x36B7:0xFD13
Profile: 0

DPI stages (profile 0):
  #   X DPI   Y DPI   link
* 1     200     200      1
  2     800     800      1
  3    1000    1000      1
  4    2000    2000      1
  5   16000   16000      1

RGB lighting:
  profile  mode          colour    brightness  speed
* 0      breathing     #01FFFF         1/9     3/9
  1      breathing     #0000FF         5/9     2/9
  2      breathing     #00FF00         5/9     2/9
  3      breathing     #FF00FF         5/9     2/9
  4      breathing     #FFFF00         5/9     2/9
```

## GUI

The optional PySide6 desktop app covers everything the CLI can do and adds live previews,
draft editing and one-click backups:

```bash
x39ctl gui              # also: x39ctl-gui, or python -m x39ctl gui
x39ctl --dry-run gui    # inspect the mouse without writing anything
```

<p align="center">
  <img src="docs/assets/gui-sensor.png" alt="x39ctl GUI — Sensor &amp; DPI start screen" width="820">
</p>

The GUI is currently in Russian. It opens on the **Сенсор и DPI** (Sensor & DPI) screen:
a photo view of the mouse next to the five DPI stage buttons, a logarithmic 50–32000 DPI
slider with a spin box, **Применить** / **Сбросить** actions, a placeholder for the upcoming
polling-rate control and a **Раздельные X / Y…** button that opens the full stage editor.
The **Вид сверху** / **Вид сбоку · 12 кнопок** switch turns the photo over, and clicking a
button on the photo opens its macro binding.

| Tab | What it does |
|---|---|
| **Обзор** (Overview) | Live snapshot built around a top-down render of the mouse: click any of its 20 buttons to jump straight to that button's macro binding. Shows the active profile, current DPI, lighting summary, a DPI chart and a table of all five profiles. One-click full backup. |
| **Сенсор и DPI** (Sensor & DPI) | Edit the five DPI stages with stage buttons, a logarithmic slider and a spin box, choose the active stage and apply only what changed. **Раздельные X / Y…** opens the full editor with independent X/Y values, link flags and the **Карта ступеней** (stage map) card with the profile's sensitivity curve. |
| **Подсветка** (Lighting) | Per-profile effect picker (including experimental effects), colour field with palette, brightness/speed sliders and a live mouse preview that mirrors the selected effect, colour and speed. |
| **Кнопки** (Buttons) | Button-first macro editor with the photo view above the button table. Pick a profile and one of the 20 physical buttons (6 main, 12 side, 2 extra) on the photo or in the table; its current macro opens on the right, or an empty editor if it has none. The table shows what each button currently does (factory function, DPI action, macro or empty macro). Build the macro from blocks: mouse buttons (click, hold, release), ordinary **keyboard keys**, relative cursor moves and delays (10 ms steps). Double-click or press Enter to edit a block, press Delete to remove it, drag or use Ctrl+Up / Ctrl+Down (or Вверх/Вниз) to reorder. Unsaved edits are kept as in-memory drafts per profile and button — switch to another button and back and the draft is still there, marked amber in the table; nothing reaches the mouse until you press **Сохранить и назначить** (or Ctrl+S on this page), which stores the macro and binds it to that button in one step, choosing a free hardware cell automatically (or reusing the cell the button already uses). **Вернуть заводскую функцию** removes the macro and frees the cell when no other button uses it. A **Сырые события** toggle shows the underlying `MAP:LO:HI` triples, vendor `.MSMACRO` files can be imported, and maps/macros can be applied (**Применить всё**) or backed up (**Копия карт**). |
| **Профили** (Presets) | Save presets, browse automatic backups, restore a DPI block, a lighting record or a full preset. |
| **Настройки** (Settings) | Device details, dry-run switch, backup folder, keyboard shortcuts, version and useful links. |

<p align="center">
  <img src="docs/assets/gui-overview.png" alt="x39ctl GUI — Overview tab" width="820">
</p>

<p align="center">
  <img src="docs/assets/gui-lighting.png" alt="x39ctl GUI — Lighting tab" width="820">
</p>

<p align="center">
  <img src="docs/assets/gui-macros.png" alt="x39ctl GUI — Buttons tab" width="820">
</p>

The macro editor is block-based like the vendor tool, but not limited to its presets: a single
macro can press a keyboard key, hold a mouse button, move the cursor and wait, in any order.
Each block opens a small editor with a live preview of the resulting events, and delay and
move blocks can be edited directly by double-clicking them.

The sidebar groups the six pages, can be folded into a narrow rail, and primary actions are
single buttons that show progress and confirm success in place. The interface uses one dark
palette with a single teal accent colour. Keyboard shortcuts: `Ctrl+R` / `F5` refresh,
`Ctrl+1` … `Ctrl+6` switch pages, `Ctrl+S` saves the macro on the Buttons page,
`Enter` / `Delete` edit or remove the selected block and `Ctrl+Up` / `Ctrl+Down` move it.
Short transitions (page and banner fades, bar reveals, hover highlights, the live mouse glow)
can be disabled with `X39CTL_REDUCED_MOTION=1` or by setting the Qt app property
`reducedMotion` to `true`.

HID traffic runs on a single worker thread, so the window stays responsive; connection state,
busy indicator and success/error banners keep you informed. If the `gui` extra is not
installed, `x39ctl gui` prints the exact install command.

## Python API

```python
from x39ctl import Mouse

with Mouse() as mouse:
    print(mouse.info.product)
    print(mouse.active_profile)

    mouse.dpi.set_active_stage(3)
    mouse.dpi.set_stage(1, 200)
    mouse.dpi.set_stage(5, 16000)
    for stage in mouse.dpi.get_all().stages:
        print(stage.stage, stage.x_dpi, stage.y_dpi)

    mouse.led.set(mode="breathing", color="#FF6600", brightness=7, speed=5)
    mouse.led.set(mode="static_dim", color="cyan", brightness=3)  # experimental
```

Every write is verified by reading the value back unless `verify=False` is passed, and the
previous state is saved to `~/.x39ctl/backups` first (override with `X39CTL_BACKUP_DIR`).

## How it works

The mouse exposes a vendor HID interface with feature reports. Configuration is written to a
small register file, then committed:

```text
02 F5 00                              enter configuration mode
02 F3 <addr> 00 <len> <payload...>    write a short register block
02 F1 02 02 / 02 F1 02 10             commit
02 F5 01                              leave configuration mode
```

- DPI block: 32 bytes at `profile_address + 2`, five 6-byte records.
- LED record: 7 bytes at `0x0449 + 8*profile`, `[R][G][B][C1][level][C2][speed]`.
- Button map: 175-byte payload per profile via report `04`; each button is a 4-byte entry.
- Macro slots: 20 × 200 bytes at `0x0478 + 0xC8*slot`, 3-byte event triples.
- Raw DPI codes use 50 DPI steps up to 16000, then 100 DPI steps (high-bit encoding).

Maps and macros are read back and modified byte-for-byte, then sent with the vendor Apply
sequence (`F5 00`, system + lighting packets, five maps, five commits, used macro slots,
`F5 01`).

The verified protocol notes, register tables and effect codes are in
[docs/protocol.md](docs/protocol.md); the Python API is described in [docs/api.md](docs/api.md).
The research was done against `RDCfg.exe` statically and confirmed on real hardware;
**no vendor binaries or assets are distributed here**.

## Safety

- Backups are written before every configuration change.
- Writes are read back and compared; mismatches raise `VerificationError`.
- `--dry-run` never sends configuration writes.
- Button maps are read-modify-write and only the selected 4-byte entry changes; binding the
  left button is refused for the known-bad `0x82` value.
- Experimental effects are labelled as such — they come from the firmware's effect table but
  are not exposed by the vendor UI.
- Do not run the vendor tool and `x39ctl` at the same time.

## Development

```bash
python -m pip install -e ".[dev,gui]"
pytest                 # unit and headless GUI tests, no hardware required
ruff check .
ruff format --check .
mypy
```

The test suite uses an in-memory fake transport, so CI runs without a mouse. The GUI tests
run headless (`QT_QPA_PLATFORM=offscreen`) and are skipped automatically when PySide6 is not
installed. Hardware smoke tests are marked with `@pytest.mark.hardware` and are skipped by
default.

See [CONTRIBUTING.md](CONTRIBUTING.md) for details, and [docs/roadmap.md](docs/roadmap.md)
for what is planned next.

## License

MIT — see [LICENSE](LICENSE). "Redragon", "E-YOOSO" and "X-39 PRO" are trademarks of their
respective owners and are used only to describe compatibility.