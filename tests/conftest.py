"""Shared fixtures: an in-memory fake transport that behaves like the mouse."""

from __future__ import annotations

from pathlib import Path

import pytest

from x39ctl.backup import BackupStore
from x39ctl.dpi import DpiController
from x39ctl.led import LedController
from x39ctl.protocol import (
    LED_ADDRESS_BASE,
    LED_ADDRESS_STRIDE,
    PROFILE_ADDRESSES,
    PROFILE_COUNT,
)
from x39ctl.transport import DeviceInfo


class FakeTransport:
    """A tiny register-file emulation of the HID protocol."""

    def __init__(self) -> None:
        self.memory = bytearray(0x800)
        self.active = 0
        self.dry_run = False
        self.packets: list[bytes] = []
        self.info = DeviceInfo(
            vendor_id=0x36B7,
            product_id=0xFD13,
            product="Fake X-39 PRO",
            manufacturer="Fake",
            serial="0000",
            path=b"fake",
            usage_page=0xFFA0,
            usage=1,
        )
        for base in PROFILE_ADDRESSES:
            block = base + 2
            self.memory[block] = 3  # 0-based firmware index of stage 4
            for index in range(5):
                record = block + 2 + 6 * index
                code = 4 + 4 * index
                self.memory[record] = 1
                self.memory[record + 1] = code & 0xFF
                self.memory[record + 2] = (code >> 8) & 0xFF
                self.memory[record + 3] = code & 0xFF
                self.memory[record + 4] = (code >> 8) & 0xFF
        for profile in range(PROFILE_COUNT):
            address = LED_ADDRESS_BASE + LED_ADDRESS_STRIDE * profile
            self.memory[address : address + 7] = bytes([255, 0, 0, 2, 4, 1, 2])

    # -- lifecycle ---------------------------------------------------------
    def open(self) -> FakeTransport:
        return self

    def close(self) -> None:
        pass

    # -- protocol ----------------------------------------------------------
    def enter(self) -> None:
        pass

    def leave(self) -> None:
        pass

    def commit(self, mask: int) -> None:
        pass

    def write_short(self, address: int, payload: bytes, *, length: int | None = None) -> None:
        payload = bytes(payload)
        self.memory[address : address + len(payload)] = payload
        self.packets.append(bytes([address & 0xFF, (address >> 8) & 0xFF]) + payload)

    def read_short(self, address: int, size: int) -> bytes:
        return bytes(self.memory[address : address + size])

    def read_block(self, address: int, size: int) -> bytes:
        return bytes(self.memory[address : address + size])

    def write_report(self, report: bytes) -> None:
        report = bytes(report)
        if report[0] == 0x03 and report[1] == 0xF3 and report[2] == 0x46:
            for profile in range(PROFILE_COUNT):
                offset = 10 + 8 * profile
                address = LED_ADDRESS_BASE + LED_ADDRESS_STRIDE * profile
                self.memory[address : address + 7] = report[offset + 1 : offset + 8]
        else:
            address = report[2] | (report[3] << 8)
            length = report[4]
            self.memory[address : address + length] = report[8 : 8 + length]

    def active_profile(self) -> int:
        return self.active


@pytest.fixture()
def transport() -> FakeTransport:
    return FakeTransport()


@pytest.fixture()
def backups(tmp_path: Path) -> BackupStore:
    return BackupStore(tmp_path)


@pytest.fixture()
def dpi(transport: FakeTransport, backups: BackupStore) -> DpiController:
    return DpiController(transport, backups)  # type: ignore[arg-type]


@pytest.fixture()
def led(transport: FakeTransport, backups: BackupStore) -> LedController:
    return LedController(transport, backups)  # type: ignore[arg-type]


@pytest.fixture()
def mouse(transport: FakeTransport, backups: BackupStore):
    from x39ctl.device import Mouse

    return Mouse(transport=transport, backup_dir=backups.directory)  # type: ignore[arg-type]
