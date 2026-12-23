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
| `0x04` | up to 1024 | profile button map and hardware macro slots |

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

## Report `04`: button maps and hardware macros

The 175-byte profile button map and the twenty 200-byte macro slots live in a separate
address space accessed through feature report `0x04` (up to 1024 bytes). Only the first
`len + 8` bytes matter.

### Reading

Request (send as an **8-byte** feature report; a longer request is ignored):

```
04 F2 <addr_lo> <addr_hi> <len_lo> <len_hi> 00 00
```

Response (read with buffer `0x100` for maps, `0x400` for macro slots; wait ~50 ms):

```
04 08 <addr_lo> <addr_hi> <len> 00 FA FA <payload...>
```

The echoed address must match the request; stale replies happen if `F5 00` was not sent
recently. The payload starts at byte 8.

### Writing

```
04 F3 <addr_lo> <addr_hi> <len_lo> <len_hi> 00 00 00 <payload...> [trailing 0x30]
```

The report size is **256 bytes** for a profile map (`len = 0xAF = 175`) and **1024 bytes**
for a macro slot (`len = 0xC8 = 200`). Unused bytes are zero; macro slot writes carry
`0x30` in the last byte of the 1024-byte report, map writes leave it zero.

### Profile maps

There are five maps, one per profile. They sit at the start of the "profile block" that is
also read through report `03` at `0x40`, `0x100`, `0x1B0`, `0x260`, `0x310` (the DPI block
is at `base + 2`, so map payload bytes `2..33` overlap it; always read-modify-write, never
write a hardcoded map).

Map address = `PROFILE_ADDRESSES[profile]`; the 175-byte payload starts with a 4-byte
profile header (`05 00 01 00`, `05 00 04 00`, `05 00 02 00`, `05 00 03 00`, `05 00 04 00`
for profiles 0..4), contains DPI-like records at payload `4..33`, `06 00` at payload `64`,
and an array of 4-byte button entries starting at payload `66` (report offset `74`).

The array is split into three groups plus fixed vendor bytes (confirmed by the vendor
serializer at `0x4512b0` and the live factory map):

| Payload offset | Size | Meaning |
|---|---|---|
| `66..89` | 6 × 4 | main buttons 1..6 (Left click, Right click, Middle click, Fire key, DPI +, DPI −) |
| `90..137` | 12 × 4 | side buttons 1..12, factory `90 00 <usage> 00` |
| `138..141` | 4 | entry index 18, fixed `8d 00 00 00` (Profile Switch) |
| `142..153` | 12 | zero padding |
| `154..161` | 2 × 4 | extra buttons 1..2 (`8b 00 00 00`, `8c 00 00 00`) |
| `162..165` | 4 | fixed `ff ff ff ff` |
| `166..174` | 9 | zero padding |

`x39ctl` addresses every entry with a canonical ID `1..20` or a group token
(case-insensitive, optional separator `:`, `_`, `-` or space):

| Canonical ID | Token examples | Physical button | Entry offset |
|---|---|---|---|
| `1..6` | `main:1`/`m1` … `main:6`/`m6` | main buttons 1..6 | `66 + 4*(n-1)` |
| `7..18` | `side:1`/`s1` … `side:12`/`s12` | side buttons 1..12 | `90 + 4*(n-1)` |
| `19..20` | `extra:1`/`e1`, `extra:2`/`e2` | extra buttons 1..2 | `154 + 4*(n-1)` |

The side buttons are the printed numeric key cluster: `side:5` (`s5`) is the button
printed **5** at payload offset `106` (`90 00 22 00`), *not* main button 5
(`main:5`/`m5`, offset `82`, factory `8a 00 00 00`) and `main:6` (`m6`, offset `86`, factory
`89 00 00 00`) are the DPI + / DPI − buttons. Older `x39ctl` releases treated `5`
as main button 5 and overwrote its `8a` entry (killing DPI +) while the printed
`5` side button kept emitting keyboard `5`.

Factory entries (profiles 1..4; profile 0's header differs only in bytes `0..3`):

- main 1..6: Left click `81 00 00 00`, Right click `82 00 00 00`, Middle click `83 00 00 00`,
  Fire key `99 81 03 0a`, DPI + `8a 00 00 00`, DPI − `89 00 00 00`;
- side 1..12: `90 00 1e 00` … `90 00 27 00` (keyboard usages `1E..27` = keys `1..9, 0`),
  then `90 00 57 00` and `90 00 56 00` (keypad `+` / `-`);
- entry index 18 (payload offset `138`, not addressable): fixed `8d 00 00 00`, Profile Switch;
- extra 1..2: Scroll Up `8b 00 00 00`, Scroll Down `8c 00 00 00`.

Entry encodings:

| Entry | Meaning |
|---|---|
| `81 00 00 00` | Left click (main 1) |
| `82 00 00 00` | Right click (main 2) — see the safety note |
| `83 00 00 00` | Middle click (main 3) |
| `99 81 03 0a` | Fire key (main 4) |
| `8a 00 00 00` | DPI + (main 5) |
| `89 00 00 00` | DPI − (main 6) |
| `8b 00 00 00` / `8c 00 00 00` | Scroll Up (extra 1) / Scroll Down (extra 2, wheel) |
| `8d 00 00 00` | Profile Switch (entry index 18, fixed, not addressable) |
| `90 00 <usage> 00` | single keyboard key (HID usage, e.g. `1e` = key `1`, `22` = key `5`) |
| `91 <slot> <loops> 00` | run macro `slot` (0-based, 0..19) `loops` times (1..255) |
| `91 <slot> <flags> <flags>` with `flags` = `0x40`/`0x80` / `0xFF` | repeat-flag variants; opaque, preserved verbatim |

The vendor function table at `0x4ab960` maps logical function codes to these leading bytes
(`1`→`81`, `2`→`82`, `3`→`83`, `4`→`85`, `5`→`84`, `0x0d`→`30`, `0x30`/`0x31`→`8a`/`89`,
`0x34`/`0x35`→`8b`/`8c`, `0x3b`→`8d`, `0x3d`→`86`, `0x3e`→`87`, `0x99`→`99 81 03 0a`,
`6`→`90` + usage, `0xc8`→`91` + slot/loops, `0x1fe`→`9d`). Unbinding restores the factory
entry for that specific physical button rather than writing a disabled value.

### Macro slots

Twenty slots, numbered 0..19 in the protocol (1..20 in the API/CLI), at:

```
address(slot) = 0x0478 + 0xC8 * slot      (0x0478 .. 0x1350)
```

A slot holds a 200-byte payload of 3-byte event triples `(map, data_lo, data_hi)` followed by
zero padding (all-`0xFF` means "never programmed"). The event maps recovered from the vendor
macro editor are:

| Map | Meaning | Encoding |
| --- | --- | --- |
| `129` / `0x81` | mouse button down | `data_lo` = button code, `data_hi` = `0` |
| `1` / `0x01` | mouse button up | `data_lo` = button code, `data_hi` = `0` |
| `2` / `0x82` | relative mouse move | `data_lo` = signed X delta, `data_hi` = signed Y delta |
| `132` / `0x84` | keyboard key down | HID usage in `data_lo`, modifier byte in `data_hi` |
| `4` / `0x04` | keyboard key up | HID usage in `data_lo`, modifier byte in `data_hi` |
| `6` | **delay** | `delay_ms = 10 * ((data_hi << 8) | data_lo)` milliseconds |

The captured mouse-button codes are `01` (left), `04` (middle), `02` (right), `08` (back)
and `10` (forward); a click is therefore `81 01 00` (down) followed by `01 01 00` (up).
Map 6 is a plain delay, **not** a keyboard event and **not** a separator: `06 01 00` is a
10 ms wait, so `(6, 1, 0)` at the end of a macro is a real 10 ms pause. The vendor delay item
in the macro editor displays `10 * ((DataH << 8) | DataL)` ms. Maps `0`, `3`, `5`, `7` and
`8` were not produced by the vendor loader and remain unidentified.

The vendor macro-slot writer (`FUN_0044c7b0`) behaves as follows:

- If **any** event uses Map 6 (including the default `06 01 00`), every triple is copied
  raw and nothing is inserted.
- Otherwise it appends `06 01 00` (a 10 ms delay) after every four events and once more at
  the end, so a macro whose length is a multiple of four ends with two of them (the capture
  shows four wheel events followed by `06 01 00 06 01 00`).
- An empty macro is a single `06 01 00` followed by zeros.

Consequences for `x39ctl`:

- Parsing recognises the exact chunked layout above and hides only those automatic
  `06 01 00` delays, so `parse(to_bytes(events))` returns the same events. Any other Map-6
  delay is a real event: a macro that contains one (for example a user macro ending with an
  explicit 10 ms pause such as `mace`, or a 250 ms `06 19 00` wait) is raw mode and keeps
  every triple verbatim. A slot holding only a lone `(6, 1, 0)` plus zeros is the vendor's
  empty macro and is reported as empty.
- Re-serializing a parsed block is byte-identical: raw-mode blocks (any Map 6, such as a
  macro with a trailing 10 ms delay) are copied verbatim, and chunked blocks re-insert the
  same `06 01 00` delays.
- Importing a vendor `.MSMACRO` file (`Map_i`, `DataL_i`, `DataH_i` keys; its `Count` field is
  unreliable) gives the stored events as-is. If none of them is a Map-6 delay, `x39ctl`
  serializes them with the vendor's 4-event grouping and final 10 ms delay.
- all-`0xFF` means "never programmed"; `x39ctl` treats it as an empty slot and writes
  `06 01 00` + zeros to clear.

### Apply sequence

After changing maps or slots, the mouse only uses them after the vendor's Apply sequence:

1. `02 F5 00` (enter configuration mode)
2. system packet `03 F3 20 00 20 ...` — the device's own readback of the 64-byte system block
3. LED packet `03 F3 46 04 32 ...` — all five profiles, built from the current LED records
4. the five 256-byte profile maps, addresses `0x40 0x100 0x1B0 0x260 0x310`
5. commits `02 F1 02 04`, `01`, `02`, `08`, `10`
6. one 1024-byte report per **used** macro slot
7. `02 F5 01` (leave configuration mode)

`x39ctl` implements the whole flow, reading the current system block and LED records first
so they are preserved. Slots 0..19 accept only the address range above; writing a stage/address
out of range can freeze the mouse until it is re-plugged.

## Safety note

The profile block at `0x40`/`0x100`/... also contains button assignments and the DPI block
shares bytes with the map payload. Writing the wrong address or a hardcoded `0x82` value can
disable a button until the correct value is restored. `x39ctl` always reads a map back and
modifies only the four bytes of the selected button entry, rejects `0x82` for main button 1
(left click, canonical ID 1) only, and restores the factory entry of the exact physical
button on unbind. During research, an early prototype wrote `0x82` to the
left-button entry and broke the left button; the value `0x81` restored it. Keep a known-good
backup (`x39ctl macro backup`).

## Reference flow

The vendor "apply" sequence is:

1. `F5 00`
2. system packet `03 F3 20 00 20 ...` (scroll/poll rate)
3. LED packet `03 F3 46 04 32 ...`
4. five profile button maps `04 F3 <base> AF ...` (256 bytes each)
5. commits `04`, `01`, `02`, `08`, `10`
6. macro upload (report `04`, one 1024-byte report per used slot)
7. `F5 01`

`x39ctl` implements DPI, LED, button maps and macros; poll rate and the remaining system
settings are on the [roadmap](roadmap.md).