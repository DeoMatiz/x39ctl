"""High-level DPI control."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .backup import BackupStore
from .errors import VerificationError
from .protocol import (
    DPI_BLOCK_SIZE,
    DPI_RECORD_OFFSET,
    DpiBlock,
    DpiStage,
    dpi_block_address,
    dpi_stage_address,
    dpi_to_raw,
    encode_active_stage,
    encode_raw,
    validate_profile,
    validate_stage,
)
from .transport import Transport


@dataclass(frozen=True, slots=True)
class DpiInfo:
    """DPI state of one profile."""

    profile: int
    active_stage: int | None
    stages: tuple[DpiStage, ...]
    raw: bytes

    def stage(self, index: int) -> DpiStage:
        validate_stage(index)
        return self.stages[index - 1]

    def to_dict(self) -> dict[str, Any]:
        return {
            "profile": self.profile,
            "active_stage": self.active_stage,
            "stages": [stage.to_dict() for stage in self.stages],
            "raw": self.raw.hex(),
        }


class DpiController:
    """Read and write DPI stages of the mouse."""

    def __init__(self, transport: Transport, backups: BackupStore | None = None) -> None:
        self.transport = transport
        self.backups = backups or BackupStore()

    # -- helpers -----------------------------------------------------------
    def _profile(self, profile: int | None) -> int:
        return self.transport.active_profile() if profile is None else validate_profile(profile)

    def _read_raw(self, profile: int) -> bytes:
        return self.transport.read_block(dpi_block_address(profile), DPI_BLOCK_SIZE)

    def _read_live(self, profile: int) -> DpiBlock:
        self.transport.enter()
        try:
            raw = self._read_raw(profile)
        finally:
            self.transport.leave()
        return DpiBlock.parse(raw)

    # -- public API --------------------------------------------------------
    def read_block(self, profile: int | None = None) -> DpiBlock:
        """Read the 32-byte DPI block of *profile* (default: active profile)."""
        self.transport.enter()
        try:
            chosen = self._profile(profile)
            raw = self._read_raw(chosen)
        finally:
            self.transport.leave()
        return DpiBlock.parse(raw)

    def get_all(self, profile: int | None = None) -> DpiInfo:
        """Return active stage and all five stages of *profile*."""
        self.transport.enter()
        try:
            chosen = self._profile(profile)
            raw = self._read_raw(chosen)
        finally:
            self.transport.leave()
        block = DpiBlock.parse(raw)
        return DpiInfo(profile=chosen, active_stage=block.active_stage, stages=block.stages, raw=raw)

    def get_stage(self, stage: int, profile: int | None = None) -> DpiStage:
        """Return one DPI stage."""
        validate_stage(stage)
        return self.get_all(profile).stage(stage)

    def get_active_stage(self, profile: int | None = None) -> int | None:
        """Return the active DPI stage or ``None`` if the device value is invalid."""
        return self.get_all(profile).active_stage

    def set_active_stage(self, stage: int, *, profile: int | None = None, verify: bool = True) -> int:
        """Select the active DPI stage (1..5).

        The API uses 1-based stage numbers like the rest of the library, but
        the firmware stores a 0-based index (``0..4``). Writing ``5`` to the
        device makes the mouse stop responding, so the value is always
        converted before it reaches the wire.
        """
        validate_stage(stage)

        self.transport.enter()
        try:
            chosen = self._profile(profile)
            self.transport.write_short(dpi_block_address(chosen), bytes([encode_active_stage(stage)]))
            self.transport.commit(0x02)
            self.transport.commit(0x10)
        finally:
            self.transport.leave()

        if verify and not self.transport.dry_run:
            active = self._read_live(chosen).active_stage
            if active != stage:
                raise VerificationError(f"active DPI stage read back as {active}, expected {stage}")
        return stage

    def set_stage(
        self,
        stage: int,
        x_dpi: int,
        y_dpi: int | None = None,
        *,
        link: bool = True,
        profile: int | None = None,
        verify: bool = True,
        backup: bool = True,
    ) -> DpiStage:
        """Configure one DPI stage.

        ``x_dpi`` and ``y_dpi`` must be in 50..32000; values up to 16000 use a
        step of 50, larger values a step of 100. If ``y_dpi`` is omitted it
        equals ``x_dpi``.
        """
        validate_stage(stage)
        if y_dpi is None:
            y_dpi = x_dpi
        x_raw = encode_raw(dpi_to_raw(x_dpi))
        y_raw = encode_raw(dpi_to_raw(y_dpi))
        flag = 1 if link else 0
        payload = bytes([flag, x_raw & 0xFF, (x_raw >> 8) & 0xFF, y_raw & 0xFF, (y_raw >> 8) & 0xFF])

        self.transport.enter()
        try:
            chosen = self._profile(profile)
            if backup:
                self.backups.save_dpi(chosen, self._read_raw(chosen))
            self.transport.write_short(dpi_stage_address(chosen, stage), payload)
            self.transport.commit(0x02)
            self.transport.commit(0x10)
        finally:
            self.transport.leave()

        result = self._read_live(chosen).stages[stage - 1]
        if (
            verify
            and not self.transport.dry_run
            and (result.x_dpi, result.y_dpi, result.link) != (int(x_dpi), int(y_dpi), flag)
        ):
            raise VerificationError(
                "DPI stage verification failed: "
                f"expected x={x_dpi}, y={y_dpi}, link={flag}; "
                f"read x={result.x_dpi}, y={result.y_dpi}, link={result.link}"
            )
        return result

    def restore(
        self,
        block: DpiBlock | bytes,
        *,
        profile: int | None = None,
        verify: bool = True,
    ) -> DpiInfo:
        """Restore a whole DPI block (active stage + five records)."""
        parsed = block if isinstance(block, DpiBlock) else DpiBlock.parse(block)

        self.transport.enter()
        try:
            chosen = self._profile(profile)
            if parsed.active_stage is not None:
                self.transport.write_short(
                    dpi_block_address(chosen),
                    bytes([encode_active_stage(parsed.active_stage)]),
                )
            for index, stage in enumerate(parsed.stages):
                stage_number = index + 1
                payload = bytes(
                    [
                        stage.link & 0xFF,
                        stage.x_raw & 0xFF,
                        (stage.x_raw >> 8) & 0xFF,
                        stage.y_raw & 0xFF,
                        (stage.y_raw >> 8) & 0xFF,
                    ]
                )
                self.transport.write_short(dpi_stage_address(chosen, stage_number), payload)
            self.transport.commit(0x02)
            self.transport.commit(0x10)
        finally:
            self.transport.leave()

        info = self.get_all(chosen)
        if verify and not self.transport.dry_run:
            expected = parsed.to_bytes()
            if info.raw[DPI_RECORD_OFFSET:] != expected[DPI_RECORD_OFFSET:]:
                raise VerificationError("DPI block verification failed")
            if parsed.active_stage is not None and info.active_stage != parsed.active_stage:
                raise VerificationError("active DPI stage verification failed")
        return info

    def backup(self, profile: int | None = None) -> Path:
        """Save the current DPI block and return the backup path."""
        info = self.get_all(profile)
        return self.backups.save_dpi(info.profile, info.raw)
