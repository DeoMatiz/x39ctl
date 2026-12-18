# X-39 PRO HID protocol notes

These notes describe the subset of the vendor protocol implemented by `x39ctl`. They were
obtained by static analysis of the official configuration tool and confirmed on a real
Redragon / E-YOOSO X-39 PRO (VID `0x36B7`, PID `0xFD13`, device family `0xD3D`).

No vendor binaries or extracted assets are part of this repository. Addresses and constants
are facts about the wire protocol, not copied code.

## Transport

The mouse exposes several HID interfaces. Configuration uses the vendor-defined one:

```
usage_page = 0xFFA0
usage      = 1
```

Communication is through **feature reports** (`send_feature_report` /
`get_feature_report`), not interrupt output reports.

| Report ID | Size | Used for |
|---|---|---|
| `0x02` | 16 bytes | short commands, commits, small reads/writes |
| `0x03` | 64 bytes | block reads and the all-profile LED packet |
| `0x04` | up to 1024 | profile button map and macros (not implemented yet) |

A packet starts with the report ID, followed by an opcode:

| Opcode | Meaning |
|---|---|
| `0xF1` | commit / apply |
| `0xF2` | read / query |
| `0xF3` | write |
| `0xF5` | enter/leave configuration mode |

Multi-byte fields are little-endian.

## Configuration mode

```
02 F5 00 ... (16 bytes)   enter configuration mode
...
02 F5 01 ... (16 bytes)   leave configuration mode
```

Send `F5 00` before a batch of reads/writes and `F5 01` afterwards. After a write it is also
necessary to leave and re-enter before reading: otherwise the device returns cached data.
The official tool waits 50 ms after `F5`.

## Commits

After a write, send one or more commit packets:

```
02 F1 02 <mask> ... (16 bytes)
```

Masks observed in the vendor tool: `01`, `02`, `04`, `08`, `10`.

| Mask | Used after |
|---|---|
| `0x01` | LED / special parameter |
| `0x02` | DPI / scroll / key mapping |
| `0x04` | 64-byte LED packet |
| `0x08` | poll rate and system parameters |
| `0x10` | per-profile LED and all five profile blocks |

For DPI, `0x02` and `0x10` are both accepted; `x39ctl` sends both.

## DPI

### Layout

Each profile has a 32-byte DPI block at `PROFILE_ADDRESSES[profile] + 2`:

```
PROFILE_ADDRESSES = (0x40, 0x100, 0x1B0, 0x260, 0x310)
```

```
offset  size  meaning
0       1     active stage index (0..4 = stages 1..5; values >= 5 are invalid)
1       1     reserved (0)
2+6*i   6     stage i (i = 0..4):
                +0  link / enabled flag (normally 1)
                +1  x low
                +2  x high
                +3  y low
                +4  y high
                +5  padding (0)
```

Read the block with `03 F2 <addr> 00 20` and 64-byte feature report `0x03`.
The response header is 8 bytes; the data starts at byte 8.

### Raw values

The X-39 PRO uses 50 DPI steps up to 16000 and 100 DPI steps above:

```
code   0..320    -> DPI = code * 50              (50..16000)
code   321..     -> DPI = 16000 + (code-320)*100 (16100..32000)
```

When writing a code above 320, the 16-bit register value is
`0x8000 | (code - 0xA0)`. When reading, if the high bit is set:
`code = (value & 0x7FFF) + 0xA0`.

Examples:

| DPI | code | stored value |
|---|---|---|
| 200 | 4 | `0x0004` |
| 800 | 16 | `0x0010` |
| 1000 | 20 | `0x0014` |
| 16000 | 320 | `0x0140` |
| 16100 | 321 | `0x80A1` |
| 20000 | 360 | `0x80C8` |
| 32000 | 480 | `0x8140` |

### Writing

Active stage (1 byte):

```
02 F3 <block+0> 00 01 <index>      index = stage - 1, so 0..4
```

The firmware field is **0-based**: `0` selects stage 1 and `4` selects stage 5.
Writing `5` (or any larger value) makes the mouse stop responding until it is
re-plugged. The Python API takes 1-based stage numbers (`1..5`) and converts
them with `encode_active_stage()`; raw block dumps keep the 0-based byte, and
`DpiBlock.parse()` reports the 1-based `active_stage` (or `None` if the stored
index is outside `0..4`).

One stage (5 bytes, no padding byte):

```
02 F3 <block+4+6*(stage-1)> 00 05 <link> <xlo> <xhi> <ylo> <yhi>
```

Then commit `02 F1 02 02` and `02 F1 02 10`.

Do **not** write the whole 32-byte block with a short packet. The firmware accepts only the
first eight bytes of `02 F3 <block> 00 20 ...` and zeroes the remaining stage records.

## Lighting

Each profile has a 7-byte LED record at `0x0449 + 8*profile`:

```
[R][G][B][C1][level][C2][speed]
```

- `level = 9 - brightness` (0 = maximum, 9 = minimum);
- `speed` is the effect speed (0..9);
- `(C1, C2)` identifies the effect.

Read:

```
02 F2 <addr> 00 04 07      -> 16-byte response, data from byte 8
```

Write one profile:

```
02 F3 <addr> 00 04 07 <7 bytes>
```

Write all five profiles at once (as the vendor tool does):

```
03 F3 46 04 32 00 00 00
   <80 R G B C1 level C2 speed> x 5
```

The full packet is followed by commit `02 F1 02 04`; single-profile writes use
`02 F1 02 10`.

### Effects

Effects exposed by the official UI for the X-39 PRO:

| UI name | mode | C1 | C2 | colour | brightness | speed |
|---|---|---|---|---|---|---|
| BREATHING | 0 | 2 | 1 | yes | yes | yes |
| RAINBOW | 1 | 3 | 1 | no | yes | yes |
| FULL LIGHTED | 2 | 1 | 1 | yes | always max | no |
| FLASH | 6 | 4 | 1 | yes | yes | yes |
| OFF | 7 | 0 | 0 | no | no | no |

The firmware table also contains combinations that the vendor UI does not expose:

| Name in `x39ctl` | C1 | C2 | Notes |
|---|---|---|---|
| `mode3` | 5 | 1 | colour, brightness, speed |
| `mode4` | 6 | 0 | colour, brightness, speed |
| `mode5` | 7 | 0 | colour, brightness, speed |
| `mode8` | 2 | 3 | colour, brightness, speed |
| `static_dim` | 1 | 2 | constant colour with adjustable brightness |

These are marked experimental because only the wire encoding is confirmed, not the visual
result on every firmware revision.

## Safety note

The profile block at `0x40`/`0x100`/... also contains button assignments. Writing to the
wrong address can disable a button until the correct value is restored. `x39ctl` only writes
the DPI block (`+2`) and the LED records (`0x0449 + 8*profile`); it never writes the button
area. During research, an early prototype wrote to `0x82` (left-button mapping) and broke the
left button; the value `0x81` restored it. Keep a known-good preset.

## Reference flow

The vendor "apply" sequence is approximately:

1. `F5 00`
2. system packet `03 F3 20 20 ...` (scroll/poll rate)
3. LED packet `03 F3 46 04 32 ...`
4. five profile button maps `04 F3 <base> AF ...` (256 bytes each)
5. commits `04`, `01`, `02`, `08`, `10`
6. macro upload (report `04`)
7. `F5 01`

`x39ctl` implements the DPI/LED parts of this flow. Poll rate, buttons and macros are on the
[roadmap](roadmap.md).