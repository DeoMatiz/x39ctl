"""High-level device facade."""

from __future__ import annotations

from pathlib import Path

from .backup import BackupStore
from .dpi import DpiController
from .led import LedController
from .macro_controller import MacroController
from .transport import DeviceInfo, Transport, enumerate_devices


class Mouse:
    """A connected X-39 PRO.

    Use it as a context manager so the HID handle is always released::

        with Mouse() as mouse:
            mouse.dpi.set_active_stage(3)
            mouse.led.set(mode="breathing", color="#FF6600")
    """

    def __init__(
        self,
        *,
        path: bytes | str | None = None,
        dry_run: bool = False,
        settle: float = 0.05,
        backup_dir: Path | str | None = None,
        transport: Transport | None = None,
    ) -> None:
        """Create a facade. Pass *transport* to inject a fake in tests."""
        backups = BackupStore(backup_dir)
        self.transport = transport or Transport(path=path, dry_run=dry_run, settle=settle)
        self.dpi = DpiController(self.transport, backups)
        self.led = LedController(self.transport, backups)
        self.macros = MacroController(self.transport, backups)

    def open(self) -> Mouse:
        self.transport.open()
        return self

    def close(self) -> None:
        self.transport.close()

    def __enter__(self) -> Mouse:
        return self.open()

    def __exit__(self, *exc: object) -> None:
        self.close()

    @property
    def info(self) -> DeviceInfo:
        """Information about the opened HID interface."""
        if self.transport.info is None:
            raise RuntimeError("device is not open")
        return self.transport.info

    @property
    def active_profile(self) -> int:
        """Index of the active onboard profile (0..4)."""
        self.transport.enter()
        try:
            return self.transport.active_profile()
        finally:
            self.transport.leave()

    @staticmethod
    def enumerate() -> list[DeviceInfo]:
        """List all matching HID interfaces without opening one."""
        return enumerate_devices()
