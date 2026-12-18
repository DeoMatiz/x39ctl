"""Exception hierarchy for :mod:`x39ctl`."""

from __future__ import annotations


class X39Error(Exception):
    """Base class for all library errors."""


class DeviceNotFoundError(X39Error):
    """The mouse, or its vendor HID interface, could not be found."""


class ProtocolError(X39Error):
    """The device returned an unexpected or malformed response."""


class VerificationError(ProtocolError):
    """A write did not read back as expected."""


class BackupError(X39Error):
    """A backup could not be written or read."""
