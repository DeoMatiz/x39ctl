# Contributing to x39ctl

Thanks for your interest! This is a small, hardware-focused project, so clear reports and
small, well-tested patches are especially valuable.

## Development setup

```bash
git clone https://github.com/DeoMatiz/x39ctl
cd x39ctl
python -m venv .venv
# Windows: .venv\Scripts\activate
source .venv/bin/activate
python -m pip install -e ".[hardware,dev]"
pre-commit install
```

The unit test suite uses an in-memory fake transport and does **not** need a mouse:

```bash
pytest
ruff check .
ruff format --check .
mypy
```

## Project layout

```
src/x39ctl/        library code (protocol, transport, controllers, CLI)
tests/             unit tests with a fake HID transport
docs/              protocol notes, platform notes, roadmap
```

- `protocol.py` — pure functions and dataclasses, no HID side effects.
- `transport.py` — the only place that talks to `hidapi`.
- `dpi.py`, `led.py` — high-level controllers; all writes are verified.
- `preset.py` — full-device JSON snapshots.
- `cli.py` — argparse-based command line.

## Hardware testing

If you have an X-39 PRO:

```bash
x39ctl info
x39ctl dpi list
x39ctl led list
```

Before changing anything, save a preset:

```bash
x39ctl preset save my-mouse.json
```

Then try a write and re-apply the preset afterwards. Hardware tests are marked with
`@pytest.mark.hardware` and are skipped unless `X39CTL_HARDWARE_TESTS=1` is set:

```bash
# Linux/macOS
X39CTL_HARDWARE_TESTS=1 pytest -m hardware
# PowerShell
$env:X39CTL_HARDWARE_TESTS="1"; pytest -m hardware
```

Never test unknown addresses on a device you rely on. A wrong byte can disable a button
until the correct value is restored (see the note about the left mouse button in
`docs/protocol.md`).

## Adding support for another mouse

1. Collect `hid.enumerate()` output and the vendor interface descriptor.
2. Capture feature reports from the vendor tool (Wireshark/USBPcap or a thin hidapi logger).
3. Add the VID/PID and any protocol differences behind a small device profile.
4. Include a read-only hardware test and document what was verified.

Please do not commit vendor binaries, installers, firmware or extracted assets.

## Commit style

Conventional Commits are appreciated but not required:

```
feat(led): add static_dim effect
fix(dpi): retry stale feature-report reads
docs(protocol): document high-bit DPI encoding
```

## Pull request checklist

- [ ] `pytest`, `ruff check .`, `ruff format --check .` and `mypy` pass.
- [ ] New behaviour is covered by a unit test where possible.
- [ ] Hardware-dependent changes mention the exact model and firmware tested.
- [ ] Documentation is updated (`README.md`, `docs/protocol.md`, `CHANGELOG.md`).
- [ ] No vendor binaries or copyrighted assets are included.

By contributing you agree that your work is licensed under the project's MIT license.