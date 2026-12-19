"""Shared fixtures: an in-memory fake transport that behaves like the mouse."""

from __future__ import annotations

from pathlib import Path

import pytest

from x39ctl.backup import BackupStore
from x39ctl.dpi import DpiController
from x39ctl.led import LedController
from x39ctl.macro import (
    BUTTON_MAP_SIZE,
    MACRO_RECORD_SIZE,
    MACRO_SLOT_COUNT,
    macro_slot_address,
)
from x39ctl.macro_controller import MacroController
from x39ctl.protocol import (
    LED_ADDRESS_BASE,
    LED_ADDRESS_STRIDE,
    PROFILE_ADDRESSES,
    PROFILE_COUNT,
)
from x39ctl.transport import DeviceInfo

#: Captured factory button-map payload (profile 1 in the vendor capture).
DEFAULT_MAP_PAYLOAD = bytes.fromhex(
    "05000400010500050000010a000a0000011400140000011e001e0000012800"
    "28000000000000000000000000000000000000000000000000000000000000"
    "000006008100000082000000830000009981030a8a0000008900000090001e"
    "0090001f009000200090002100900022009000230090002400900025009000"
    "26009000270090005700900056008d0000000000000000000000000000008b"
    "0000008c000000ffffffff000000000000000000"
)
MAP_HEADERS = {
    0: bytes.fromhex("05000100"),
    1: bytes.fromhex("05000400"),
    2: bytes.fromhex("05000200"),
    3: bytes.fromhex("05000300"),
    4: bytes.fromhex("05000400"),
}


def default_map_payload(profile: int) -> bytes:
    assert len(DEFAULT_MAP_PAYLOAD) == BUTTON_MAP_SIZE
    return MAP_HEADERS[profile] + DEFAULT_MAP_PAYLOAD[4:]


class FakeTransport:
    """A tiny register-file emulation of the HID protocol."""

    def __init__(self) -> None:
        self.memory = bytearray(0x1600)
        self.active = 0
        self.dry_run = False
        self.packets: list[bytes] = []
        self.commits: list[int] = []
        self.report04_writes: list[tuple[int, bytes, int, int]] = []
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
        # The button map at PROFILE_ADDRESSES[p] and the 32-byte DPI block at
        # PROFILE_ADDRESSES[p] + 2 overlap (the DPI block is map payload
        # bytes 2..33), so the maps are preloaded first and DPI is written on
        # top of them, exactly like the real device's register layout.
        for profile in range(PROFILE_COUNT):
            self.memory[PROFILE_ADDRESSES[profile] : PROFILE_ADDRESSES[profile] + BUTTON_MAP_SIZE] = (
                default_map_payload(profile)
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
        for slot in range(1, MACRO_SLOT_COUNT + 1):
            address = macro_slot_address(slot)
            self.memory[address : address + MACRO_RECORD_SIZE] = b"\xff" * MACRO_RECORD_SIZE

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
        self.commits.append(mask)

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
        self.packets.append(report)
        if self.dry_run:
            return
        if report[0] == 0x03 and report[1] == 0xF3 and report[2] == 0x46:
            for profile in range(PROFILE_COUNT):
                offset = 10 + 8 * profile
                address = LED_ADDRESS_BASE + LED_ADDRESS_STRIDE * profile
                self.memory[address : address + 7] = report[offset + 1 : offset + 8]
        else:
            address = report[2] | (report[3] << 8)
            length = report[4]
            self.memory[address : address + length] = report[8 : 8 + length]

    def read_report04(self, address: int, size: int, *, buffer: int | None = None, retries: int = 3) -> bytes:
        if not 0 < size <= 0x3FC:
            raise ValueError(f"report 04 read size must be 1..1020, got {size}")
        return bytes(self.memory[address : address + size])

    def write_report04(self, address: int, payload: bytes, *, size: int = 256, extra: int = 0) -> None:
        payload = bytes(payload)
        if size not in (256, 1024):
            raise ValueError(f"report 04 write size must be 256 or 1024, got {size}")
        if not 0 < len(payload) <= size - 8:
            raise ValueError(f"report 04 payload must be 1..{size - 8} bytes, got {len(payload)}")
        if not self.dry_run:
            self.memory[address : address + len(payload)] = payload
        self.report04_writes.append((address, payload, size, extra))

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
def macros(transport: FakeTransport, backups: BackupStore) -> MacroController:
    return MacroController(transport, backups)  # type: ignore[arg-type]


@pytest.fixture()
def mouse(transport: FakeTransport, backups: BackupStore):
    from x39ctl.device import Mouse

    return Mouse(transport=transport, backup_dir=backups.directory)  # type: ignore[arg-type]
