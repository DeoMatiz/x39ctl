"""Serialised access to the mouse for the graphical interface.

All HID work happens on one worker thread. The GUI only receives plain data
objects through Qt signals, so a slow or unplugged device can never freeze the
window.
"""

from __future__ import annotations

import contextlib
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal, Slot

from ..device import Mouse
from ..dpi import DpiInfo
from ..errors import DeviceNotFoundError, ProtocolError, VerificationError, X39Error
from ..led import LedInfo
from ..macro_controller import MacroInfo
from ..protocol import (
    DPI_BLOCK_SIZE,
    LED_RECORD_SIZE,
    DpiBlock,
    dpi_block_address,
    led_address,
    parse_led_record,
)
from ..transport import DeviceInfo

MouseFactory = Callable[[], Mouse]


@dataclass(frozen=True, slots=True)
class DeviceState:
    """Everything the GUI needs after a successful read."""

    info: DeviceInfo
    active_profile: int
    dpi: DpiInfo
    led: LedInfo
    macros: MacroInfo


def read_state(mouse: Mouse) -> DeviceState:
    """Read the device in one go (called on the worker thread)."""
    dpi = mouse.dpi.get_all()
    led = mouse.led.get_all()
    macros = mouse.macros.get_all()
    return DeviceState(
        info=mouse.info,
        active_profile=led.active_profile,
        dpi=dpi,
        led=led,
        macros=macros,
    )


def read_live_state(mouse: Mouse, previous: DeviceState | None) -> DeviceState:
    """Read the fast-changing part of the device for background polling.

    DPI and lighting are re-read because the mouse can change its active
    profile or DPI stage on its own (for example with the onboard buttons).
    Macros and the device descriptor only change through x39ctl, which
    publishes a complete state after every write, so the last known values
    are reused. Without a previous state the full :func:`read_state` is used.
    """
    if previous is None:
        return read_state(mouse)
    # Keep the config-mode session as short as possible: the X-39 PRO drops
    # ordinary mouse input while it is handling vendor reports, so a poll must
    # be one enter/leave pair with three reads instead of two controller calls
    # (which used to take ~0.5 s and swallow clicks every 1.5 s).
    transport = mouse.transport
    transport.enter()
    try:
        active = transport.active_profile()
        led_raw = transport.read_short(led_address(active), LED_RECORD_SIZE)
        dpi_raw = transport.read_block(dpi_block_address(active), DPI_BLOCK_SIZE)
    finally:
        transport.leave()

    states = list(previous.led.states)
    states[active] = parse_led_record(led_raw, active)
    led = LedInfo(active_profile=active, states=tuple(states))
    block = DpiBlock.parse(dpi_raw)
    dpi = DpiInfo(
        profile=active,
        active_stage=block.active_stage,
        stages=block.stages,
        raw=dpi_raw,
    )
    return DeviceState(
        info=previous.info,
        active_profile=active,
        dpi=dpi,
        led=led,
        macros=previous.macros,
    )


def friendly_error(exc: BaseException) -> str:
    """Turn an exception into a useful message for the banner."""
    text = str(exc).strip() or exc.__class__.__name__
    if isinstance(exc, DeviceNotFoundError):
        return (
            f"{text}\n\n"
            "Check that the mouse is connected directly or through a powered hub. "
            "On Linux, install the udev rule from docs/linux.md. "
            "Close the official vendor tool before retrying."
        )
    if isinstance(exc, VerificationError):
        return (
            f"{text}\n\n"
            "The mouse rejected the value or returned cached data. Your previous settings "
            "were backed up automatically; press Apply to retry."
        )
    if isinstance(exc, ProtocolError):
        return f"{text}\n\nThe mouse returned an unexpected response. Reconnect it and retry."
    if isinstance(exc, X39Error):
        return text
    if isinstance(exc, OSError):
        return f"{text}\n\nThe HID device may have been unplugged or is busy in another application."
    return f"{exc.__class__.__name__}: {text}"


class _TaskSignals(QObject):
    succeeded = Signal(int, object)
    failed = Signal(int, object)


class _Task(QRunnable):
    def __init__(self, task_id: int, fn: Callable[[], Any], signals: _TaskSignals) -> None:
        super().__init__()
        self._task_id = task_id
        self._fn = fn
        self._signals = signals

    def run(self) -> None:
        try:
            result = self._fn()
        except Exception as exc:
            self._signals.failed.emit(self._task_id, exc)
        else:
            self._signals.succeeded.emit(self._task_id, result)


class DeviceService(QObject):
    """A small serial task queue around :class:`x39ctl.Mouse`."""

    stateChanged = Signal(object)
    liveStateChanged = Signal(object)
    connectionChanged = Signal(bool)
    busyChanged = Signal(bool)
    busyLabel = Signal(str)
    errorRaised = Signal(str)

    def __init__(
        self,
        mouse_factory: MouseFactory | None = None,
        *,
        dry_run: bool = False,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._custom_factory = mouse_factory is not None
        self._factory: MouseFactory = mouse_factory or (lambda: Mouse(dry_run=dry_run))
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(1)
        self._signals = _TaskSignals(self)
        self._signals.succeeded.connect(self._on_success)
        self._signals.failed.connect(self._on_failure)
        self._pending: dict[int, Callable[[Any], None]] = {}
        self._critical: dict[int, bool] = {}
        self._silent: dict[int, bool] = {}
        self._next_id = 0
        self._active = 0
        self._tasks = 0
        self._online = False
        self._shutdown = False
        self._mouse: Mouse | None = None
        self.last_state: DeviceState | None = None
        self.dry_run = dry_run

    # -- public API --------------------------------------------------------
    @property
    def is_busy(self) -> bool:
        """True while a visible (non-silent) task is running."""
        return self._active > 0

    @property
    def has_pending(self) -> bool:
        """True while any task, including a silent poll, is running or queued."""
        return self._tasks > 0

    def refresh(self) -> None:
        """Read the current device state in the background."""
        self.run(read_state, self._deliver_state, label="Reading mouse…", critical=True)

    def poll(self) -> bool:
        """Start a silent background poll if nothing else is in flight.

        Unlike :meth:`refresh` this does not raise ``busyChanged`` or show a
        status-bar label, so the interface does not flicker every interval.
        The result is emitted through :attr:`liveStateChanged` only when the
        device state actually differs from the last known one. Returns
        ``True`` when a poll task was started.
        """
        if self._shutdown or self._tasks > 0:
            return False
        previous = self.last_state if self._online else None

        def done(result: object) -> None:
            if not isinstance(result, DeviceState):
                return
            if previous is not None and result == self.last_state:
                return
            self.last_state = result
            self.liveStateChanged.emit(result)

        self.run(
            lambda mouse: read_live_state(mouse, previous),
            done,
            critical=True,
            silent=True,
        )
        return True

    def run(
        self,
        fn: Callable[[Mouse], Any],
        done: Callable[[Any], None],
        *,
        label: str = "",
        critical: bool = False,
        silent: bool = False,
    ) -> None:
        """Run *fn* with the open mouse and call *done* on the GUI thread.

        Silent tasks are serialised like any other task but do not toggle the
        busy state, the progress indicator or the status-bar label.
        """
        if self._shutdown:
            raise RuntimeError("device service is shutting down")
        self._next_id += 1
        task_id = self._next_id
        self._pending[task_id] = done
        self._critical[task_id] = critical
        self._silent[task_id] = silent
        self._tasks += 1
        if not silent:
            self._active += 1
            if self._active == 1:
                self.busyChanged.emit(True)
            if label:
                self.busyLabel.emit(label)
        self._pool.start(_Task(task_id, lambda: self._call(fn), self._signals))

    def run_detached(
        self,
        fn: Callable[[], Any],
        done: Callable[[Any], None],
        *,
        label: str = "",
    ) -> None:
        """Run a task that does not need the mouse (still serialised with HID work)."""
        if self._shutdown:
            raise RuntimeError("device service is shutting down")
        self._next_id += 1
        task_id = self._next_id
        self._pending[task_id] = done
        self._critical[task_id] = False
        self._silent[task_id] = False
        self._tasks += 1
        self._active += 1
        if self._active == 1:
            self.busyChanged.emit(True)
        if label:
            self.busyLabel.emit(label)
        self._pool.start(_Task(task_id, fn, self._signals))

    def publish(self, state: DeviceState) -> None:
        """Broadcast a freshly read state to every page."""
        self.last_state = state
        self.stateChanged.emit(state)

    def set_dry_run(self, dry_run: bool) -> None:
        """Switch dry-run mode; the current handle is released on the worker."""
        if self._shutdown or dry_run == self.dry_run:
            return
        self.dry_run = dry_run

        def apply_flag() -> bool:
            if not self._custom_factory:
                self._factory = lambda: Mouse(dry_run=dry_run)
            self._disconnect()
            return dry_run

        self.last_state = None

        def switched(_result: object) -> None:
            self._online = False
            self.connectionChanged.emit(False)
            self.refresh()

        self.run_detached(apply_flag, switched)

    def shutdown(self) -> None:
        """Wait for the worker and release the HID handle."""
        self._shutdown = True
        self._pool.waitForDone(3000)
        if self._mouse is not None:
            try:
                self._mouse.close()
            finally:
                self._mouse = None

    # -- worker side -------------------------------------------------------
    def _call(self, fn: Callable[[Mouse], Any]) -> Any:
        return fn(self._ensure_mouse())

    def _ensure_mouse(self) -> Mouse:
        if self._mouse is None:
            mouse = self._factory()
            mouse.open()
            self._mouse = mouse
        return self._mouse

    def _disconnect(self) -> None:
        mouse, self._mouse = self._mouse, None
        if mouse is not None:
            with contextlib.suppress(Exception):
                mouse.close()

    # -- GUI side ----------------------------------------------------------
    @Slot(int, object)
    def _on_success(self, task_id: int, result: object) -> None:
        done = self._pending.pop(task_id, None)
        critical = self._critical.pop(task_id, False)
        silent = self._silent.pop(task_id, False)
        try:
            if done is not None:
                done(result)
            if critical and not self._online:
                self._online = True
                self.connectionChanged.emit(True)
        finally:
            self._finish(silent)

    @Slot(int, object)
    def _on_failure(self, task_id: int, exc: object) -> None:
        self._pending.pop(task_id, None)
        critical = self._critical.pop(task_id, False)
        silent = self._silent.pop(task_id, False)
        was_online = self._online
        try:
            if isinstance(exc, (DeviceNotFoundError, OSError)) or critical:
                self._disconnect()
                if was_online or not silent:
                    self._online = False
                    self.connectionChanged.emit(False)
            # A silent poll that keeps failing while already offline stays quiet
            # instead of showing the same error banner on every interval.
            if not silent or was_online:
                self.errorRaised.emit(
                    friendly_error(exc if isinstance(exc, BaseException) else Exception(str(exc)))
                )
        finally:
            self._finish(silent)

    def _finish(self, silent: bool = False) -> None:
        self._tasks = max(0, self._tasks - 1)
        if silent:
            return
        self._active = max(0, self._active - 1)
        if self._active == 0:
            self.busyChanged.emit(False)

    @Slot(object)
    def _deliver_state(self, result: object) -> None:
        state = result
        if not isinstance(state, DeviceState):
            return
        self.last_state = state
        self.stateChanged.emit(state)
