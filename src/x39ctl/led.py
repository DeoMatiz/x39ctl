"""High-level RGB lighting control."""

from __future__ import annotations

import colorsys
import time
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .backup import BackupStore, load_led_records
from .colors import RGB, parse_color
from .errors import VerificationError
from .protocol import (
    LED_RECORD_SIZE,
    PROFILE_COUNT,
    LedState,
    build_led_record,
    led_address,
    parse_led_record,
    resolve_mode,
    validate_brightness,
    validate_profile,
    validate_speed,
)
from .transport import Transport


@dataclass(frozen=True, slots=True)
class LedInfo:
    """Lighting state of all profiles."""

    active_profile: int
    states: tuple[LedState, ...]

    def get(self, profile: int) -> LedState:
        validate_profile(profile)
        return self.states[profile]

    def to_dict(self) -> dict[str, Any]:
        return {
            "active_profile": self.active_profile,
            "states": [state.to_dict() for state in self.states],
        }


class LedController:
    """Read and write per-profile lighting."""

    def __init__(self, transport: Transport, backups: BackupStore | None = None) -> None:
        self.transport = transport
        self.backups = backups or BackupStore()

    # -- helpers -----------------------------------------------------------
    def _profile(self, profile: int | None) -> int:
        return self.transport.active_profile() if profile is None else validate_profile(profile)

    def _read(self, profile: int) -> bytes:
        return self.transport.read_short(led_address(profile), LED_RECORD_SIZE)

    def _read_live(self, profile: int) -> LedState:
        self.transport.enter()
        try:
            raw = self._read(profile)
        finally:
            self.transport.leave()
        return parse_led_record(raw, profile)

    def _write_all(self, records: dict[int, bytes]) -> None:
        report = bytearray(64)
        report[0:5] = bytes([0x03, 0xF3, 0x46, 0x04, 0x32])
        for profile in range(PROFILE_COUNT):
            record = bytes(records[profile])
            if len(record) != LED_RECORD_SIZE:
                raise ValueError(f"LED record must be {LED_RECORD_SIZE} bytes")
            offset = 10 + 8 * profile
            report[offset] = 0x80
            report[offset + 1 : offset + 1 + LED_RECORD_SIZE] = record
        self.transport.write_report(report)

    # -- public API --------------------------------------------------------
    def get(self, profile: int | None = None) -> LedState:
        """Return the lighting state of one profile."""
        self.transport.enter()
        try:
            chosen = self._profile(profile)
            raw = self._read(chosen)
        finally:
            self.transport.leave()
        return parse_led_record(raw, chosen)

    def get_all(self) -> LedInfo:
        """Return the lighting state of all five profiles."""
        self.transport.enter()
        try:
            active = self.transport.active_profile()
            states = tuple(parse_led_record(self._read(profile), profile) for profile in range(PROFILE_COUNT))
        finally:
            self.transport.leave()
        return LedInfo(active_profile=active, states=states)

    def set(
        self,
        mode: int | str | None = None,
        color: RGB | str | None = None,
        brightness: int | None = None,
        speed: int | None = None,
        *,
        profile: int | None = None,
        verify: bool = True,
        backup: bool = True,
    ) -> LedState:
        """Change one or more properties of a profile's lighting.

        Omitted values are preserved. ``mode`` may be a name (``breathing``,
        ``rainbow``, ``static``, ``flash``, ``off``, ``mode3``..``mode8``,
        ``static_dim``) or an index ``0..8``.
        """
        if mode is None and color is None and brightness is None and speed is None:
            raise ValueError("nothing to change")

        self.transport.enter()
        try:
            chosen = self._profile(profile)
            current_raw = self._read(chosen)
            if backup:
                self.backups.save_led({chosen: current_raw}, profile=chosen)
            current = parse_led_record(current_raw, chosen)

            if mode is None:
                if current.mode_key is None:
                    raise ValueError(
                        f"profile {chosen}: unknown current effect "
                        f"(C1={current.c1}, C2={current.c2}); specify a mode"
                    )
                mode_key: int | str = current.mode_key
                definition = resolve_mode(mode_key)[1]
            else:
                mode_key, definition = resolve_mode(mode)

            rgb = parse_color(color) if color is not None else current.color
            level = validate_brightness(brightness) if brightness is not None else current.brightness
            effect_speed = validate_speed(speed) if speed is not None else current.speed
            record = build_led_record(mode_key, rgb, level, effect_speed)
            self.transport.write_short(led_address(chosen), record)
            self.transport.commit(0x10)
        finally:
            self.transport.leave()

        result = self._read_live(chosen)
        if verify and not self.transport.dry_run:
            expected_brightness = level if definition.uses_brightness else 9
            if result.mode_key != mode_key:
                raise VerificationError(f"LED mode verification failed: {mode_key!r} -> {result.mode_key!r}")
            if result.color != tuple(rgb):
                raise VerificationError(f"LED colour verification failed: {rgb} -> {result.color}")
            if result.brightness != expected_brightness:
                raise VerificationError(
                    f"LED brightness verification failed: {expected_brightness} -> {result.brightness}"
                )
        return result

    def off(self, *, profile: int | None = None) -> LedState:
        """Turn the lighting off."""
        return self.set(mode="off", profile=profile)

    def on(
        self,
        color: RGB | str = "white",
        mode: int | str = "static",
        *,
        profile: int | None = None,
    ) -> LedState:
        """Turn the lighting on in a constant-colour mode."""
        return self.set(mode=mode, color=color, profile=profile)

    def palette(
        self,
        colors: Iterable[RGB | str],
        *,
        verify: bool = True,
    ) -> LedInfo:
        """Assign different colours to all five profiles, preserving their modes."""
        parsed = [parse_color(color) for color in colors]
        if not parsed:
            raise ValueError("palette must contain at least one colour")

        self.transport.enter()
        try:
            current = {profile: self._read(profile) for profile in range(PROFILE_COUNT)}
            updated: dict[int, bytes] = {}
            for profile in range(PROFILE_COUNT):
                record = bytearray(current[profile])
                record[0:3] = bytes(parsed[profile % len(parsed)])
                updated[profile] = bytes(record)
            self._write_all(updated)
            self.transport.commit(0x04)
        finally:
            self.transport.leave()

        info = self.get_all()
        if verify and not self.transport.dry_run:
            for profile in range(PROFILE_COUNT):
                if info.states[profile].color != parsed[profile % len(parsed)]:
                    raise VerificationError(f"palette verification failed for profile {profile}")
        return info

    def cycle(
        self,
        seconds: float = 10.0,
        *,
        step: float = 0.12,
        profile: int | None = None,
        mode: int | str | None = "breathing",
        saturation: float = 1.0,
        value: float = 1.0,
    ) -> LedState:
        """Software colour cycle (a small extra that the vendor tool lacks)."""
        if seconds <= 0:
            raise ValueError("seconds must be positive")
        if step <= 0:
            raise ValueError("step must be positive")

        self.transport.enter()
        try:
            chosen = self._profile(profile)
            current = parse_led_record(self._read(chosen), chosen)
            mode_key: int | str = (
                resolve_mode(mode)[0] if mode is not None else (current.mode_key or "breathing")
            )
            start = time.monotonic()
            while True:
                elapsed = time.monotonic() - start
                if elapsed >= seconds:
                    break
                hue = (elapsed / seconds * 720.0) % 360.0
                red, green, blue = colorsys.hsv_to_rgb(hue / 360.0, saturation, value)
                rgb = (int(red * 255), int(green * 255), int(blue * 255))
                record = build_led_record(mode_key, rgb, current.brightness, current.speed)
                self.transport.write_short(led_address(chosen), record)
                self.transport.commit(0x10)
                time.sleep(step)
        finally:
            self.transport.leave()
        return self._read_live(chosen)

    def restore(
        self,
        path: Path | str | None = None,
        *,
        records: dict[int, bytes] | None = None,
        profile: int | None = None,
        verify: bool = True,
    ) -> LedInfo:
        """Restore LED records from a backup file or a mapping of raw records."""
        if path is not None:
            source = load_led_records(path)
        elif records is not None:
            source = {int(key): bytes(value) for key, value in records.items()}
        else:
            raise ValueError("provide either path or records")
        if not source:
            raise ValueError("empty LED backup")

        self.transport.enter()
        try:
            if profile is not None:
                chosen = validate_profile(profile)
                record = source.get(chosen)
                if record is None:
                    raise ValueError(f"no LED record for profile {chosen}")
                self.transport.write_short(led_address(chosen), record)
                self.transport.commit(0x10)
                targets = [chosen]
            else:
                current = {index: self._read(index) for index in range(PROFILE_COUNT)}
                current.update(
                    {index: record for index, record in source.items() if 0 <= index < PROFILE_COUNT}
                )
                self._write_all(current)
                self.transport.commit(0x04)
                targets = list(range(PROFILE_COUNT))
        finally:
            self.transport.leave()

        info = self.get_all()
        if verify and not self.transport.dry_run:
            for index in targets:
                expected = source.get(index)
                if expected is not None and info.states[index].raw != expected:
                    raise VerificationError(f"LED restore verification failed for profile {index}")
        return info

    def backup(self, profile: int | None = None) -> Path:
        """Save current LED records and return the backup path."""
        info = self.get_all()
        if profile is None:
            records = {index: state.raw for index, state in enumerate(info.states)}
            return self.backups.save_led(records)
        chosen = validate_profile(profile)
        return self.backups.save_led({chosen: info.states[chosen].raw}, profile=chosen)
