"""Low-level HID transport for the X-39 PRO vendor interface."""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass
from typing import Any

from .errors import DeviceNotFoundError, ProtocolError
from .protocol import PRODUCT_ID, USAGE, USAGE_PAGE, VENDOR_ID

log = logging.getLogger(__name__)

_ENTER_REPORT = bytes([0x02, 0xF5, 0x00]) + bytes(13)
_LEAVE_REPORT = bytes([0x02, 0xF5, 0x01]) + bytes(13)


@dataclass(frozen=True, slots=True)
class DeviceInfo:
    """Human-readable information about a HID interface."""

    vendor_id: int
    product_id: int
    product: str | None
    manufacturer: str | None
    serial: str | None
    path: bytes | str
    release_number: int | None = None
    usage_page: int | None = None
    usage: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "vendor_id": f"0x{self.vendor_id:04X}",
            "product_id": f"0x{self.product_id:04X}",
            "product": self.product,
            "manufacturer": self.manufacturer,
            "serial": self.serial,
            "release_number": self.release_number,
            "usage_page": None if self.usage_page is None else f"0x{self.usage_page:04X}",
            "usage": self.usage,
        }


def _import_hid() -> Any:
    try:
        import hid
    except ImportError as exc:  # pragma: no cover - depends on the environment
        raise DeviceNotFoundError(
            'the "hidapi" package is not installed; install it with: pip install "x39ctl[hardware]"'
        ) from exc
    return hid


def enumerate_devices() -> list[DeviceInfo]:
    """Return all HID interfaces matching the X-39 PRO vendor/product IDs."""
    hid = _import_hid()
    result: list[DeviceInfo] = []
    for entry in hid.enumerate(VENDOR_ID, PRODUCT_ID):
        result.append(
            DeviceInfo(
                vendor_id=int(entry.get("vendor_id", VENDOR_ID)),
                product_id=int(entry.get("product_id", PRODUCT_ID)),
                product=entry.get("product_string"),
                manufacturer=entry.get("manufacturer_string"),
                serial=entry.get("serial_number"),
                path=entry["path"],
                release_number=entry.get("release_number"),
                usage_page=entry.get("usage_page"),
                usage=entry.get("usage"),
            )
        )
    return result


class Transport:
    """Feature-report transport with a small safety layer.

    Parameters
    ----------
    path:
        Optional HID path. By default the first interface with
        ``usage_page=0xFFA0, usage=1`` is used.
    dry_run:
        When true, configuration writes are logged but not sent. Reads and
        mode switches still happen, so the current state can be inspected.
    settle:
        Seconds to sleep after every feature report.
    """

    def __init__(
        self,
        *,
        path: bytes | str | None = None,
        dry_run: bool = False,
        settle: float = 0.05,
    ) -> None:
        self.path = path
        self.dry_run = dry_run
        self.settle = settle
        self.info: DeviceInfo | None = None
        self._device: Any = None
        self._lock = threading.RLock()
        self.packets: list[bytes] = []

    # -- lifecycle ---------------------------------------------------------
    def open(self) -> Transport:
        if self._device is not None:
            return self
        hid = _import_hid()
        candidates = enumerate_devices()
        if not candidates:
            raise DeviceNotFoundError(
                "X-39 PRO not found (VID 0x36B7, PID 0xFD13). "
                "Check the cable and, on Linux, install the udev rule from docs/linux.md."
            )

        chosen: DeviceInfo | None = None
        for candidate in candidates:
            if self.path is not None and candidate.path == self.path:
                chosen = candidate
                break
            if candidate.usage_page == USAGE_PAGE and candidate.usage == USAGE:
                chosen = candidate
                break
        if chosen is None:
            raise DeviceNotFoundError(
                f"vendor interface usage_page=0x{USAGE_PAGE:04X}, usage={USAGE} not found. "
                f"Available interfaces: {[c.usage_page for c in candidates]}"
            )

        device = hid.device()
        device.open_path(chosen.path)
        self._device = device
        self.info = chosen
        log.debug("opened %s", chosen.path)
        return self

    def close(self) -> None:
        with self._lock:
            if self._device is not None:
                try:
                    self._device.close()
                finally:
                    self._device = None
                    log.debug("closed")

    @property
    def is_open(self) -> bool:
        return self._device is not None

    def __enter__(self) -> Transport:
        return self.open()

    def __exit__(self, *exc: object) -> None:
        self.close()

    def _require_open(self) -> Any:
        if self._device is None:
            raise DeviceNotFoundError("device is not open; use 'with Mouse() as mouse:' or call open()")
        return self._device

    # -- raw reports -------------------------------------------------------
    def _send(self, report: bytes | bytearray, *, wait: float | None = None, is_write: bool = False) -> int:
        report = bytes(report)
        with self._lock:
            if is_write and self.dry_run:
                self.packets.append(report)
                log.info("dry-run: would send %s", report.hex(" "))
                return len(report)
            device = self._require_open()
            log.debug("TX %s", report.hex(" "))
            sent = int(device.send_feature_report(report))
            time.sleep(self.settle if wait is None else wait)
            if sent < 0:
                raise ProtocolError(f"send_feature_report failed: {report.hex(' ')}")
            self.packets.append(report)
            return sent

    def _get(self, report_id: int, length: int) -> bytes:
        with self._lock:
            device = self._require_open()
            data = bytes(device.get_feature_report(report_id, length))
            time.sleep(0.01)
            if not data:
                raise ProtocolError(f"empty response for report 0x{report_id:02X}")
            log.debug("RX %s", data.hex(" "))
            return data

    # -- configuration mode / commit --------------------------------------
    def enter(self) -> None:
        self._send(_ENTER_REPORT, wait=0.06)

    def leave(self) -> None:
        self._send(_LEAVE_REPORT, wait=0.06)

    def commit(self, mask: int) -> None:
        report = bytearray(16)
        report[0], report[1], report[2], report[3] = 0x02, 0xF1, 0x02, mask & 0xFF
        self._send(report, wait=0.06, is_write=True)

    # -- generic short writes / reads -------------------------------------
    def write_short(self, address: int, payload: bytes, *, length: int | None = None) -> None:
        payload = bytes(payload)
        if length is None:
            length = len(payload)
        if not 0 <= length <= 8:
            raise ValueError(f"short write length must be 0..8, got {length}")
        report = bytearray(16)
        report[0], report[1] = 0x02, 0xF3
        report[2], report[3] = address & 0xFF, (address >> 8) & 0xFF
        report[4] = length
        report[8 : 8 + len(payload)] = payload
        self._send(report, is_write=True)

    def read_short(self, address: int, size: int, *, retries: int = 3) -> bytes:
        if size > 0x10:
            raise ValueError(f"short read size must be <= 16, got {size}")
        report = bytearray(16)
        report[0], report[1] = 0x02, 0xF2
        report[2], report[3] = address & 0xFF, (address >> 8) & 0xFF
        report[4] = size
        last_error = ""
        for attempt in range(retries):
            self._send(report, wait=0.03 + 0.02 * attempt)
            response = self._get(0x02, 0x10)
            if len(response) >= 8 + size and response[0] == 0x02:
                echoed = response[2] | (response[3] << 8)
                if echoed == address:
                    return response[8 : 8 + size]
                last_error = f"response address {echoed:#06x} does not match {address:#06x}"
            else:
                last_error = f"unexpected short response: {response.hex(' ')}"
            log.debug("stale short read (attempt %d/%d): %s", attempt + 1, retries, last_error)
        raise ProtocolError(last_error)

    def read_block(self, address: int, size: int, *, retries: int = 3) -> bytes:
        if not 0 < size <= 0x40:
            raise ValueError(f"block read size must be 1..64, got {size}")
        report = bytearray(64)
        report[0], report[1] = 0x03, 0xF2
        report[2], report[3] = address & 0xFF, (address >> 8) & 0xFF
        report[4] = size
        last_error = ""
        for attempt in range(retries):
            self._send(report, wait=0.03 + 0.02 * attempt)
            response = self._get(0x03, 0x40)
            if len(response) >= 8 + size and response[0] == 0x03 and response[1] == 0x08:
                echoed = response[2] | (response[3] << 8)
                if echoed == address:
                    return response[8 : 8 + size]
                last_error = f"response address {echoed:#06x} does not match {address:#06x}"
            else:
                last_error = f"unexpected block response: {response.hex(' ')}"
            log.debug("stale block read (attempt %d/%d): %s", attempt + 1, retries, last_error)
        raise ProtocolError(last_error)

    def write_report(self, report: bytes | bytearray) -> None:
        """Send a complete feature report (used for the 64-byte LED packet)."""
        self._send(report, is_write=True)

    # -- device helpers ----------------------------------------------------
    def active_profile(self) -> int:
        response = self.read_short(0x2C, 1)
        profile = response[0]
        if not 0 <= profile < 5:
            raise ProtocolError(f"device reported invalid active profile {profile}")
        return profile
