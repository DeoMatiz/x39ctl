"""High-level button-map and hardware-macro control (Report ``0x04``).

The official tool only ever writes button maps and macro slots as part of its
*Apply* sequence: a system packet, a lighting packet, the five profile maps,
five commit reports and finally one 1024-byte report per macro slot that a
button map references. :class:`MacroController` mirrors that sequence, so a
single :meth:`MacroController.bind` call takes effect immediately instead of
depending on undocumented staging behaviour of a bare map write.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .backup import BackupStore, load_macros_backup
from .errors import VerificationError
from .macro import (
    BUTTON_MAP_SIZE,
    MACRO_PAYLOAD_SIZE,
    MACRO_SLOT_COUNT,
    ButtonLike,
    ButtonMap,
    MacroBlock,
    MacroEvent,
    macro_slot_address,
    parse_button,
    used_macro_slots,
    validate_loops,
    validate_slot,
)
from .protocol import (
    LED_RECORD_SIZE,
    PROFILE_ADDRESSES,
    PROFILE_COUNT,
    led_address,
    validate_profile,
)
from .transport import Transport

log = logging.getLogger(__name__)

MAP_REPORT_SIZE = 256
MACRO_REPORT_SIZE = 1024
MACRO_REPORT_EXTRA = 0x30
SYSTEM_ADDRESS = 0x20
SYSTEM_SIZE = 0x20

#: Commit masks the official tool sends after writing the profile maps.
COMMIT_ORDER = (0x04, 0x01, 0x02, 0x08, 0x10)


@dataclass(frozen=True, slots=True)
class MacroInfo:
    """Button maps and macro slots of the whole device."""

    active_profile: int
    maps: tuple[ButtonMap, ...]
    slots: tuple[MacroBlock, ...]

    def button_map(self, profile: int) -> ButtonMap:
        """Return the button map of *profile* (0-based)."""
        return self.maps[validate_profile(profile)]

    def slot(self, slot: int) -> MacroBlock:
        """Return macro *slot* (1-based)."""
        return self.slots[validate_slot(slot) - 1]

    def slot_usage(self) -> dict[int, tuple[tuple[int, int], ...]]:
        """Map each bound macro slot to ``(profile, button)`` pairs."""
        usage: dict[int, list[tuple[int, int]]] = {}
        for profile, button_map in enumerate(self.maps):
            for binding in button_map.bindings:
                if binding.macro is not None:
                    usage.setdefault(binding.macro.slot, []).append((profile, binding.button))
        return {slot: tuple(pairs) for slot, pairs in sorted(usage.items())}

    def to_dict(self) -> dict[str, Any]:
        usage = self.slot_usage()
        slots: list[dict[str, Any]] = []
        for index, block in enumerate(self.slots):
            slot = index + 1
            item = block.to_dict()
            item.update(
                {
                    "slot": slot,
                    "address": f"0x{macro_slot_address(slot):04X}",
                    "programmed": not block.is_unprogrammed,
                    "used_by": [
                        {
                            "profile": profile,
                            "button": button,
                            "button_name": parse_button(button).name,
                            "button_short": parse_button(button).short,
                        }
                        for profile, button in usage.get(slot, ())
                    ],
                }
            )
            slots.append(item)
        return {
            "active_profile": self.active_profile,
            "maps": [button_map.to_dict() for button_map in self.maps],
            "slots": slots,
        }


@dataclass(frozen=True, slots=True)
class _ApplyState:
    """Everything the vendor *Apply* sequence sends to the mouse."""

    system: bytes
    leds: dict[int, bytes]
    maps: dict[int, bytes]
    slots: dict[int, bytes]


class MacroController:
    """Read and write per-profile button maps and the twenty macro slots."""

    def __init__(self, transport: Transport, backups: BackupStore | None = None) -> None:
        self.transport = transport
        self.backups = backups or BackupStore()

    # -- helpers -----------------------------------------------------------
    def _profile(self, profile: int | None) -> int:
        return self.transport.active_profile() if profile is None else validate_profile(profile)

    def _read_map_raw(self, profile: int) -> bytes:
        return self.transport.read_report04(PROFILE_ADDRESSES[profile], BUTTON_MAP_SIZE)

    def _read_slot_raw(self, slot: int) -> bytes:
        return self.transport.read_report04(macro_slot_address(slot), MACRO_PAYLOAD_SIZE)

    def _write_map_raw(self, profile: int, raw: bytes) -> None:
        self.transport.write_report04(PROFILE_ADDRESSES[profile], raw, size=MAP_REPORT_SIZE)

    def _write_slot_raw(self, slot: int, raw: bytes) -> None:
        self.transport.write_report04(
            macro_slot_address(slot),
            raw,
            size=MACRO_REPORT_SIZE,
            extra=MACRO_REPORT_EXTRA,
        )

    def _commit_maps(self) -> None:
        for mask in COMMIT_ORDER:
            self.transport.commit(mask)

    @staticmethod
    def _system_packet(system: bytes) -> bytearray:
        packet = bytearray(64)
        packet[0:5] = bytes((0x03, 0xF3, 0x20, 0x00, 0x20))
        packet[8 : 8 + len(system)] = system
        return packet

    @staticmethod
    def _led_packet(records: Mapping[int, bytes]) -> bytearray:
        packet = bytearray(64)
        packet[0:5] = bytes((0x03, 0xF3, 0x46, 0x04, 0x32))
        for profile in range(PROFILE_COUNT):
            record = bytes(records[profile])
            if len(record) != LED_RECORD_SIZE:
                raise ValueError(f"LED record must be {LED_RECORD_SIZE} bytes")
            offset = 10 + 8 * profile
            packet[offset] = 0x80
            packet[offset + 1 : offset + 1 + LED_RECORD_SIZE] = record
        return packet

    @staticmethod
    def _slot_payload(events: Iterable[MacroEvent] | MacroBlock | bytes) -> bytes:
        if isinstance(events, MacroBlock):
            return events.to_bytes()
        if isinstance(events, (bytes, bytearray)):
            payload = bytes(events)
            if len(payload) != MACRO_PAYLOAD_SIZE:
                raise ValueError(f"raw macro payload must be {MACRO_PAYLOAD_SIZE} bytes, got {len(payload)}")
            return payload
        return MacroBlock.from_events(events).to_bytes()

    def _collect(
        self,
        *,
        map_overrides: Mapping[int, bytes] | None = None,
        slot_overrides: Mapping[int, bytes] | None = None,
    ) -> _ApplyState:
        """Read the state needed by Apply and apply the pending overrides."""
        system = self.transport.read_block(SYSTEM_ADDRESS, SYSTEM_SIZE)
        leds = {
            profile: self.transport.read_short(led_address(profile), LED_RECORD_SIZE)
            for profile in range(PROFILE_COUNT)
        }
        maps = {profile: self._read_map_raw(profile) for profile in range(PROFILE_COUNT)}
        if map_overrides:
            maps.update({int(profile): bytes(raw) for profile, raw in map_overrides.items()})

        used = set(used_macro_slots(ButtonMap.parse(raw) for raw in maps.values()))
        if slot_overrides:
            used.update(int(slot) for slot in slot_overrides)
        slots = {slot: self._read_slot_raw(slot) for slot in sorted(used)}
        if slot_overrides:
            slots.update({int(slot): bytes(raw) for slot, raw in slot_overrides.items()})
        return _ApplyState(system=system, leds=leds, maps=maps, slots=slots)

    def _fill_slots(self, state: _ApplyState) -> None:
        """Read macro slots referenced by *state*'s maps that are not loaded yet."""
        used = set(used_macro_slots(ButtonMap.parse(raw) for raw in state.maps.values()))
        for slot in sorted(used - set(state.slots)):
            state.slots[slot] = self._read_slot_raw(slot)

    def _send_apply(self, state: _ApplyState) -> None:
        """Send the vendor Apply sequence for *state*."""
        self.transport.write_report(self._system_packet(state.system))
        self.transport.write_report(self._led_packet(state.leds))
        for profile in range(PROFILE_COUNT):
            self._write_map_raw(profile, state.maps[profile])
        self._commit_maps()
        for slot, payload in sorted(state.slots.items()):
            block = MacroBlock.parse(payload)
            if block.is_unprogrammed:
                payload = MacroBlock.from_events(()).to_bytes()
            self._write_slot_raw(slot, payload)

    def _verify_apply(self, state: _ApplyState) -> None:
        if self.transport.read_block(SYSTEM_ADDRESS, SYSTEM_SIZE) != state.system:
            raise VerificationError("system block verification failed")
        for profile in range(PROFILE_COUNT):
            if self.transport.read_short(led_address(profile), LED_RECORD_SIZE) != state.leds[profile]:
                raise VerificationError(f"LED verification failed for profile {profile}")
            if self._read_map_raw(profile) != state.maps[profile]:
                raise VerificationError(f"button map verification failed for profile {profile}")
        for slot, payload in state.slots.items():
            actual = MacroBlock.parse(self._read_slot_raw(slot))
            if actual.events != MacroBlock.parse(payload).events or actual.is_unprogrammed:
                raise VerificationError(f"macro slot {slot} verification failed")

    # -- reads -------------------------------------------------------------
    def get_map(self, profile: int | None = None) -> ButtonMap:
        """Read the button map of *profile* (default: the active profile)."""
        self.transport.enter()
        try:
            chosen = self._profile(profile)
            raw = self._read_map_raw(chosen)
        finally:
            self.transport.leave()
        return ButtonMap.parse(raw)

    def get_slot(self, slot: int) -> MacroBlock:
        """Read macro *slot* (1-based)."""
        validate_slot(slot)
        self.transport.enter()
        try:
            raw = self._read_slot_raw(slot)
        finally:
            self.transport.leave()
        return MacroBlock.parse(raw)

    def get_all(self) -> MacroInfo:
        """Read the active profile, all five button maps and all twenty slots."""
        self.transport.enter()
        try:
            active = self.transport.active_profile()
            maps = tuple(ButtonMap.parse(self._read_map_raw(profile)) for profile in range(PROFILE_COUNT))
            slots = tuple(
                MacroBlock.parse(self._read_slot_raw(slot)) for slot in range(1, MACRO_SLOT_COUNT + 1)
            )
        finally:
            self.transport.leave()
        return MacroInfo(active_profile=active, maps=maps, slots=slots)

    # -- macro slots -------------------------------------------------------
    def set_slot(
        self,
        slot: int,
        events: Iterable[MacroEvent] | MacroBlock | bytes,
        *,
        apply: bool = False,
        verify: bool = True,
        backup: bool = True,
    ) -> MacroBlock:
        """Program macro *slot* with *events* (or a raw 200-byte payload).

        An empty event sequence writes the vendor's empty macro: a single
        10 ms delay (``06 01 00``) followed by zeros. With ``apply=True`` the
        whole vendor Apply sequence is sent, which is also what makes a slot
        referenced by a button map active; otherwise only the 1024-byte slot
        report is written.
        """
        validate_slot(slot)
        payload = self._slot_payload(events)
        block = MacroBlock.parse(payload)

        self.transport.enter()
        try:
            if backup:
                self.backups.save_macros(slots={slot: self._read_slot_raw(slot)})
            if apply:
                state = self._collect(slot_overrides={slot: payload})
                self._send_apply(state)
            else:
                self._write_slot_raw(slot, payload)
        finally:
            self.transport.leave()

        result = self.get_slot(slot)
        if (
            verify
            and not self.transport.dry_run
            and (result.events != block.events or (bool(block.events) and result.is_unprogrammed))
        ):
            raise VerificationError(
                f"macro slot {slot} read back as {result.raw[:24].hex(' ')}, expected {payload[:24].hex(' ')}"
            )
        return block if self.transport.dry_run else result

    def clear_slot(
        self, slot: int, *, apply: bool = False, verify: bool = True, backup: bool = True
    ) -> MacroBlock:
        """Replace macro *slot* with an empty macro."""
        return self.set_slot(slot, (), apply=apply, verify=verify, backup=backup)

    # -- button bindings ---------------------------------------------------
    def bind(
        self,
        button: ButtonLike,
        slot: int,
        loops: int = 1,
        *,
        profile: int | None = None,
        apply: bool = True,
        verify: bool = True,
        backup: bool = True,
    ) -> ButtonMap:
        """Bind physical *button* to macro *slot* (1..20).

        *button* is a canonical ID ``1..20`` or a token: ``main:1..6``/``m1..m6``,
        ``side:1..12``/``s1..s12``, ``extra:1..2``/``e1..e2``. Canonical IDs are
        ``1..6`` = main buttons, ``7..18`` = side buttons and ``19..20`` = extra
        buttons. For example ``"s5"`` is the side button printed ``5``.

        The updated map is sent as part of the full vendor Apply sequence, so
        the new binding is active as soon as the call returns.
        """
        ref = parse_button(button)
        validate_slot(slot)
        validate_loops(loops)

        self.transport.enter()
        try:
            chosen = self._profile(profile)
            state = self._collect()
            current = ButtonMap.parse(state.maps[chosen])
            if backup:
                self.backups.save_macros(maps={chosen: current.raw})
            updated = current.bind_button(ref, slot, loops)
            state.maps[chosen] = updated.to_bytes()
            if apply:
                self._fill_slots(state)
                self._send_apply(state)
            else:
                self._write_map_raw(chosen, state.maps[chosen])
                self._commit_maps()
        finally:
            self.transport.leave()

        result = self.get_map(chosen)
        if verify and not self.transport.dry_run and result.raw != updated.raw:
            raise VerificationError(
                f"button map verification failed for profile {chosen} {ref.name} ({ref.short})"
            )
        return updated if self.transport.dry_run else result

    def unbind(
        self,
        button: ButtonLike,
        *,
        profile: int | None = None,
        apply: bool = True,
        verify: bool = True,
        backup: bool = True,
    ) -> ButtonMap:
        """Restore the factory function of physical *button*.

        Accepts the same canonical IDs and group tokens as :meth:`bind`.
        """
        ref = parse_button(button)

        self.transport.enter()
        try:
            chosen = self._profile(profile)
            state = self._collect()
            current = ButtonMap.parse(state.maps[chosen])
            if backup:
                self.backups.save_macros(maps={chosen: current.raw})
            updated = current.unbind_button(ref)
            state.maps[chosen] = updated.to_bytes()
            if apply:
                self._send_apply(state)
            else:
                self._write_map_raw(chosen, state.maps[chosen])
                self._commit_maps()
        finally:
            self.transport.leave()

        result = self.get_map(chosen)
        if verify and not self.transport.dry_run and result.raw != updated.raw:
            raise VerificationError(
                f"button map verification failed for profile {chosen} {ref.name} ({ref.short})"
            )
        return updated if self.transport.dry_run else result

    # -- full apply / backup / restore ------------------------------------
    def apply(self, *, verify: bool = True, backup: bool = True) -> MacroInfo:
        """Re-send maps, lighting and macros like the vendor APPLY button."""
        self.transport.enter()
        try:
            state = self._collect()
            if backup:
                self.backups.save_macros(maps=state.maps, slots=state.slots)
            self._send_apply(state)
        finally:
            self.transport.leave()

        if verify and not self.transport.dry_run:
            self.transport.enter()
            try:
                self._verify_apply(state)
            finally:
                self.transport.leave()
        return self.get_all()

    def backup(self) -> Path:
        """Save all button maps and macro slots to a JSON backup."""
        info = self.get_all()
        return self.backups.save_macros(
            maps={profile: info.maps[profile].raw for profile in range(PROFILE_COUNT)},
            slots={slot: info.slots[slot - 1].raw for slot in range(1, MACRO_SLOT_COUNT + 1)},
        )

    def restore(self, path: Path | str, *, verify: bool = True, apply: bool = True) -> MacroInfo:
        """Restore maps and slots from :meth:`backup` output."""
        maps_raw, slots_raw = load_macros_backup(path)
        if not maps_raw and not slots_raw:
            raise ValueError(f"macro backup {path} contains no maps or slots")
        for profile, raw in maps_raw.items():
            validate_profile(profile)
            if len(raw) != BUTTON_MAP_SIZE:
                raise ValueError(f"button map for profile {profile} must be {BUTTON_MAP_SIZE} bytes")
        for slot, raw in slots_raw.items():
            validate_slot(slot)
            if len(raw) != MACRO_PAYLOAD_SIZE:
                raise ValueError(f"macro slot {slot} must be {MACRO_PAYLOAD_SIZE} bytes")

        self.transport.enter()
        try:
            if apply:
                state = self._collect(map_overrides=maps_raw, slot_overrides=slots_raw)
                self._send_apply(state)
            else:
                for profile, raw in sorted(maps_raw.items()):
                    self._write_map_raw(profile, raw)
                if maps_raw:
                    self._commit_maps()
                for slot, raw in sorted(slots_raw.items()):
                    self._write_slot_raw(slot, raw)
        finally:
            self.transport.leave()

        if verify and not self.transport.dry_run:
            self.transport.enter()
            try:
                for profile, raw in maps_raw.items():
                    if self._read_map_raw(profile) != raw:
                        raise VerificationError(
                            f"button map restore verification failed for profile {profile}"
                        )
                for slot, raw in slots_raw.items():
                    expected = MacroBlock.parse(raw)
                    actual = MacroBlock.parse(self._read_slot_raw(slot))
                    if actual.events != expected.events or (expected.events and actual.is_unprogrammed):
                        raise VerificationError(f"macro slot {slot} restore verification failed")
            finally:
                self.transport.leave()
        return self.get_all()
