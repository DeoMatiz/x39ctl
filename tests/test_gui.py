"""Headless tests for the PySide6 interface.

Qt's ``offscreen`` platform plugin is selected before PySide6 is imported, so
these tests run without a display server. They are skipped automatically when
the optional ``gui`` extra is not installed.
"""

from __future__ import annotations

import os
import time
from collections.abc import Callable
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("PySide6")

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QColor, QKeyEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from conftest import FakeTransport
from x39ctl.backup import BackupStore
from x39ctl.cli import build_parser, main
from x39ctl.device import Mouse
from x39ctl.errors import DeviceNotFoundError
from x39ctl.gui import theme
from x39ctl.gui.dpi_widgets import DpiSpinBox
from x39ctl.gui.main_window import MainWindow
from x39ctl.gui.service import DeviceService, read_live_state, read_state
from x39ctl.gui.theme import apply_theme
from x39ctl.macro import (
    BUTTON_TABLE_OFFSET,
    DEFAULT_BUTTON_ENTRIES,
    MACRO_SLOT_COUNT,
    SIDE_TABLE_OFFSET,
    MacroBlock,
    MacroEvent,
    macro_slot_address,
)
from x39ctl.protocol import LED_ADDRESS_BASE, PROFILE_ADDRESSES

ServiceFactory = Callable[[Path], DeviceService]


@pytest.fixture(scope="session")
def qapp() -> QApplication:
    app = QApplication.instance()
    if not isinstance(app, QApplication):
        app = QApplication(["pytest"])
    apply_theme(app)
    return app


def wait_until(app: QApplication, predicate: Callable[[], bool], timeout: float = 8.0) -> bool:
    """Spin the Qt event loop until *predicate* is true (worker tasks finish)."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        app.processEvents()
        if predicate():
            for _ in range(3):
                app.processEvents()
            return True
        time.sleep(0.005)
    app.processEvents()
    return False


@pytest.fixture()
def make_window(qapp: QApplication, tmp_path: Path):
    created: list[tuple[MainWindow, DeviceService]] = []

    def build(
        *,
        transport: FakeTransport | None = None,
        auto_refresh: bool = True,
        dry_run: bool = False,
        service_factory: ServiceFactory | None = None,
        poll_interval_ms: int = 0,
        idle_probe: Callable[[], float] | None = None,
    ) -> tuple[MainWindow, DeviceService, FakeTransport]:
        fake = transport if transport is not None else FakeTransport()
        backup_dir = tmp_path / "backups"
        backup_dir.mkdir(exist_ok=True)
        if service_factory is None:

            def factory() -> Mouse:
                return Mouse(transport=fake, backup_dir=backup_dir)

            service = DeviceService(factory, dry_run=dry_run)
        else:
            service = service_factory(backup_dir)
        window = MainWindow(
            service,
            backup_dir=backup_dir,
            dry_run=dry_run,
            auto_refresh=auto_refresh,
            poll_interval_ms=poll_interval_ms,
            idle_probe=idle_probe or (lambda: 999.0),
        )
        window.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        window.show()
        created.append((window, service))
        return window, service, fake

    yield build
    for window, service in created:
        window.close()
        service.shutdown()
        window.deleteLater()
    qapp.processEvents()


def test_window_refreshes_against_fake_device(make_window, qapp: QApplication) -> None:
    window, service, _transport = make_window()
    assert wait_until(qapp, lambda: window._connected and not window._busy and service.last_state is not None)

    assert window.status_pill.text.text() == "Подключено"
    assert window.busy_label.text() == "Готово"
    assert window.progress.isVisible() is False

    overview = window.overview
    assert overview.tile_profile.value.text() == "Профиль 1"
    assert overview.tile_dpi.value.text() == "800"
    assert overview.tile_light.value.text() == "Дыхание"
    assert overview.tile_connection.value.text() == "Подключено"
    assert overview._rows[0]["effect"].text() == "Дыхание"

    dpi_page = window.dpi_page
    assert dpi_page._loaded_active == 4
    assert dpi_page._rows[3].radio.isChecked()
    assert dpi_page._rows[0].values() == (200, 200, True)

    lighting = window.lighting_page
    assert lighting._mode_key == 0
    assert lighting.color_edit.text() == "#FF0000"
    assert lighting.brightness.value() == 5
    assert lighting.speed.value() == 2

    about = window.about_page
    assert about._fields["product"].text() == "Fake X-39 PRO"
    assert about._fields["ids"].text() == "0x36B7 / 0xFD13"
    assert about._fields["profile"].text() == "1 из 5"
    assert about._fields["interface"].text() == "fake"

    assert window.presets_page.save_button.isEnabled() is True
    assert window.presets_page.restore_button.isEnabled() is False


def test_navigation_switches_pages(make_window) -> None:
    window, _service, _transport = make_window(auto_refresh=False)

    assert window._nav_buttons[3].text() == "Кнопки"
    assert window._nav_buttons[4].text() == "Профили"
    assert window._nav_buttons[5].text() == "Настройки"

    window.navigate(2)
    assert window.stack.currentIndex() == 2
    assert window._nav_buttons[2].isChecked()

    window._nav_buttons[4].click()
    assert window.stack.currentIndex() == 4
    assert window._nav_buttons[4].isChecked()
    assert not window._nav_buttons[2].isChecked()

    window.navigate(99)
    window.navigate(-1)
    assert window.stack.currentIndex() == 4


def test_navigation_shortcuts_and_sidebar_refresh(make_window, monkeypatch) -> None:
    from PySide6.QtTest import QTest

    window, service, _transport = make_window(auto_refresh=False)
    window.hide()
    window.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, False)
    window.show()
    window.activateWindow()
    assert QTest.qWaitForWindowActive(window, 1000)

    # The sidebar Refresh is a quiet secondary action with a painted icon and shortcut hint.
    assert window.refresh_button.property("variant") is None
    assert window.refresh_button.icon().isNull() is False
    assert "Ctrl+R" in window.refresh_button.toolTip()
    assert "Ctrl+1" in window._nav_buttons[0].toolTip()
    assert "Ctrl+6" in window._nav_buttons[5].toolTip()

    calls: list[int] = []
    monkeypatch.setattr(service, "refresh", lambda: calls.append(1))
    window.refresh()
    QTest.keyClick(window, Qt.Key.Key_R, Qt.KeyboardModifier.ControlModifier)
    QTest.keyClick(window, Qt.Key.Key_F5)
    assert len(calls) == 3

    QTest.keyClick(window, Qt.Key.Key_4, Qt.KeyboardModifier.ControlModifier)
    assert window.stack.currentIndex() == 3
    assert window._nav_buttons[3].isChecked()
    QTest.keyClick(window, Qt.Key.Key_1, Qt.KeyboardModifier.ControlModifier)
    assert window.stack.currentIndex() == 0
    assert window._nav_buttons[0].isChecked()

    # The about page documents the shortcuts.
    rows = window.about_page.shortcut_rows
    assert ("Ctrl+R / F5", "Прочитать мышь заново") in rows
    assert ("Ctrl+S", "Сохранить и назначить макрос на странице «Кнопки»") in rows


def test_ctrl_s_saves_macro_only_on_macros_page(make_window, qapp: QApplication) -> None:
    from PySide6.QtTest import QTest

    window, service, _transport = make_window()
    assert wait_until(qapp, lambda: window._connected and not window._busy and service.last_state is not None)
    window.hide()
    window.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, False)
    window.show()
    window.activateWindow()
    assert QTest.qWaitForWindowActive(window, 1000)
    page = window.macros_page
    assert "Ctrl+S" in page.save_button.toolTip()
    window.navigate(3)
    page.select_button("main:4")
    page.editor.setPlainText("129:1:0\n1:1:0")
    QTest.keyClick(window, Qt.Key.Key_S, Qt.KeyboardModifier.ControlModifier)
    assert wait_until(
        qapp,
        lambda: (
            not window._busy
            and service.last_state is not None
            and service.last_state.macros.maps[0].binding_at(4).slot == 1
        ),
    )

    # On another page Ctrl+S leaves the draft alone and writes nothing.
    window.navigate(0)
    page.select_button("side:3")
    page.editor.setPlainText("129:1:0\n1:1:0")
    QTest.keyClick(window, Qt.Key.Key_S, Qt.KeyboardModifier.ControlModifier)
    qapp.processEvents()
    assert service.last_state.macros.maps[0].binding_at(9).kind == "function"
    assert (0, "side:3") not in page._drafts  # still the open editor, not stashed yet


def test_page_fade_respects_reduced_motion(make_window, monkeypatch) -> None:
    from PySide6.QtWidgets import QGraphicsOpacityEffect

    window, _service, _transport = make_window(auto_refresh=False)
    monkeypatch.delenv("X39CTL_REDUCED_MOTION", raising=False)
    window.navigate(2)
    assert isinstance(window.stack.currentWidget().graphicsEffect(), QGraphicsOpacityEffect)

    monkeypatch.setenv("X39CTL_REDUCED_MOTION", "1")
    window.navigate(4)
    assert window.stack.currentWidget().graphicsEffect() is None
    assert window.stack.widget(2).graphicsEffect() is None


def test_info_banner_painted_icon_tracks_kind(make_window) -> None:
    window, _service, _transport = make_window(auto_refresh=False)
    banner = window.banner
    for kind in ("info", "success", "warning", "error"):
        banner.show_message(kind, f"message {kind}")
        assert banner.kind == kind
        assert banner.icon.kind == kind
        assert banner.icon.grab().isNull() is False
    banner.dismiss()
    assert banner.isHidden() is True
    assert banner.isVisible() is False


def test_background_poll_updates_live_state(make_window, qapp: QApplication) -> None:
    window, service, transport = make_window(poll_interval_ms=20)
    assert wait_until(qapp, lambda: window._connected and service.last_state is not None)

    transport.active = 2
    transport.memory[PROFILE_ADDRESSES[2] + 2] = 0  # external switch to stage 1
    assert wait_until(
        qapp,
        lambda: (
            service.last_state is not None
            and service.last_state.active_profile == 2
            and service.last_state.dpi.active_stage == 1
        ),
    )
    assert window.overview.tile_profile.value.text() == "Профиль 3"
    assert window.overview.tile_dpi.value.text() == "200"
    assert window.dpi_page._profile == 2
    assert window.dpi_page._rows[0].radio.isChecked()


def test_background_poll_preserves_unsaved_edits(make_window, qapp: QApplication) -> None:
    window, service, transport = make_window(poll_interval_ms=20)
    assert wait_until(qapp, lambda: window._connected and service.last_state is not None)
    dpi = window.dpi_page
    lighting = window.lighting_page

    dpi._rows[0].x_spin.setValue(1000)
    lighting.brightness.slider.setValue(9)
    assert dpi._is_dirty()
    assert lighting._draft() is not None

    transport.memory[PROFILE_ADDRESSES[0] + 2] = 1  # external switch to stage 2
    assert wait_until(qapp, lambda: dpi._loaded_active == 2)
    assert dpi._rows[0].x_spin.value() == 1000
    assert dpi._is_dirty()
    assert dpi._rows[0].status.text() == "Изменено"
    assert dpi._rows[1].radio.isChecked()
    assert lighting._draft() is not None
    assert lighting.brightness.value() == 9
    assert lighting.color_edit.text() == "#FF0000"


def test_background_poll_is_silent(make_window, qapp: QApplication) -> None:
    window, service, transport = make_window(poll_interval_ms=20)
    assert wait_until(qapp, lambda: window._connected and service.last_state is not None)
    busy_events: list[bool] = []
    service.busyChanged.connect(busy_events.append)

    transport.memory[PROFILE_ADDRESSES[0] + 2] = 1
    assert wait_until(qapp, lambda: window.dpi_page._loaded_active == 2)
    assert busy_events == []
    assert window._busy is False
    assert window.busy_label.text() == "Готово"


def test_poll_skips_while_busy_or_hidden(make_window, monkeypatch) -> None:
    window, service, _transport = make_window(auto_refresh=False, poll_interval_ms=20)
    calls: list[bool] = []
    monkeypatch.setattr(service, "poll", lambda: calls.append(True) or True)

    window._busy = True
    window._poll()
    assert calls == []

    window._busy = False
    window._on_poll_timer()
    assert calls == [True]

    window.hide()
    window._on_poll_timer()
    assert calls == [True]


def test_poll_waits_until_user_is_idle(make_window, monkeypatch) -> None:
    idle = {"seconds": 0.2}
    window, service, _transport = make_window(
        auto_refresh=False, poll_interval_ms=20, idle_probe=lambda: idle["seconds"]
    )
    calls: list[bool] = []
    monkeypatch.setattr(service, "poll", lambda: calls.append(True) or True)

    window._on_poll_timer()
    assert calls == []

    idle["seconds"] = 5.0
    window._on_poll_timer()
    assert calls == [True]


def test_live_poll_uses_one_config_session(tmp_path: Path) -> None:
    transport = FakeTransport()
    mouse = Mouse(transport=transport, backup_dir=tmp_path)
    mouse.open()
    first = read_state(mouse)

    events: list[str] = []
    original_enter, original_leave = transport.enter, transport.leave

    def enter() -> None:
        events.append("enter")
        original_enter()

    def leave() -> None:
        events.append("leave")
        original_leave()

    transport.enter = enter  # type: ignore[method-assign]
    transport.leave = leave  # type: ignore[method-assign]
    transport.active = 2
    transport.memory[PROFILE_ADDRESSES[2] + 2] = 1  # stage 2 active

    live = read_live_state(mouse, first)

    assert events == ["enter", "leave"]
    assert live.active_profile == 2
    assert live.dpi.profile == 2
    assert live.dpi.active_stage == 2
    assert live.led.active_profile == 2
    assert live.led.states[0] == first.led.states[0]
    assert live.macros is first.macros


def test_background_poll_reconnects_and_clears_banner(make_window, qapp: QApplication) -> None:
    transport = FakeTransport()
    online = {"value": False}

    def service_factory(backup_dir: Path) -> DeviceService:
        def factory() -> Mouse:
            if not online["value"]:
                raise DeviceNotFoundError("X-39 PRO not found")
            return Mouse(transport=transport, backup_dir=backup_dir)

        return DeviceService(factory)

    window, service, _transport = make_window(
        transport=transport, service_factory=service_factory, poll_interval_ms=20
    )
    assert wait_until(qapp, lambda: not window._busy and window.banner.kind == "error")
    assert window._connected is False

    online["value"] = True
    assert wait_until(qapp, lambda: window._connected and service.last_state is not None)
    assert window.status_pill.text.text() == "Подключено"
    assert window.overview.tile_profile.value.text() == "Профиль 1"
    assert window.banner.isVisible() is False


def test_dpi_stage_selection_writes_zero_based_index(make_window, qapp: QApplication) -> None:
    window, service, transport = make_window()
    assert wait_until(qapp, lambda: window._connected and not window._busy)
    page = window.dpi_page
    block = PROFILE_ADDRESSES[0] + 2

    page._rows[4].radio.click()
    assert page.apply_button.isEnabled()
    assert page._rows[4].status.text() == "Станет активной"

    page.apply_button.click()
    assert wait_until(
        qapp,
        lambda: (
            not window._busy and service.last_state is not None and service.last_state.dpi.active_stage == 5
        ),
    )

    assert transport.memory[block] == 4
    writes = [packet for packet in transport.packets if packet[:2] == block.to_bytes(2, "little")]
    assert [packet[2] for packet in writes] == [4]
    assert all(packet[2] <= 4 for packet in writes)
    assert page._loaded_active == 5
    assert page._rows[4].radio.isChecked()
    assert page._rows[4].status.text() == "Активна"
    assert page._rows[3].status.text() == ""
    assert page.apply_button.text() == "\u2713 Готово"
    assert page.apply_button.isEnabled() is False
    assert window.banner.kind == "success"


def test_dpi_edit_and_apply(make_window, qapp: QApplication) -> None:
    window, service, transport = make_window()
    assert wait_until(qapp, lambda: window._connected and not window._busy)
    page = window.dpi_page

    page._rows[0].x_spin.setValue(1200)
    assert page._rows[0].values() == (1200, 1200, True)
    assert page.apply_button.isEnabled()
    assert page._rows[0].status.text() == "Изменено"
    assert page.dirty_count.text() == "Изменено ступеней: 1"
    assert page.dirty_count.property("role") == "overline"

    page.apply_button.click()
    assert wait_until(
        qapp,
        lambda: (
            not window._busy
            and service.last_state is not None
            and service.last_state.dpi.stages[0].x_dpi == 1200
        ),
    )

    block = PROFILE_ADDRESSES[0] + 2
    record = block + 2
    code = 1200 // 50
    expected = bytes([1, code & 0xFF, code >> 8, code & 0xFF, code >> 8])
    assert bytes(transport.memory[record : record + 5]) == expected
    writes = [packet for packet in transport.packets if packet[:2] == record.to_bytes(2, "little")]
    assert writes[-1][2:] == expected
    assert page._loaded[1] == (1200, 1200, True)
    assert page.apply_button.isEnabled() is False
    assert window.banner.kind == "success"
    assert window.banner.isVisible()
    assert list(window._backup_dir.glob("dpi_p0_*.bin"))


def test_dpi_spinbox_snaps_to_firmware_steps(qapp: QApplication) -> None:
    assert DpiSpinBox.snap(1) == 50
    assert DpiSpinBox.snap(824) == 800
    assert DpiSpinBox.snap(16000) == 16000
    assert DpiSpinBox.snap(16140) == 16100
    assert DpiSpinBox.snap(16160) == 16200
    assert DpiSpinBox.snap(99999) == 32000

    box = DpiSpinBox()
    box.setValue(15950)
    box.stepBy(1)
    assert box.value() == 16000
    box.stepBy(1)
    assert box.value() == 16100
    box.stepBy(-1)
    assert box.value() == 16000


def test_lighting_edit_apply_and_drafts(make_window, qapp: QApplication) -> None:
    window, service, transport = make_window()
    assert wait_until(qapp, lambda: window._connected and not window._busy)
    page = window.lighting_page

    page._effect_buttons[2].click()
    assert page._mode_key == 2
    assert page.brightness.slider.isEnabled() is False
    assert page.speed.slider.isEnabled() is False
    assert page.brightness.value_label.text() == "Не используется"
    assert page.apply_button.isEnabled()

    page._effect_buttons[0].click()
    assert page.brightness.slider.isEnabled() is True
    assert page.brightness.value() == 5

    page.color_edit.setText("#00FF00")
    assert page.color_edit.property("invalid") is False
    page.color_edit.setText("#12")
    assert page.color_edit.property("invalid") is True
    assert page.color_hint.isHidden() is False
    assert "#RRGGBB" in page.color_hint.text()
    page.color_edit.setText("#00FF00")
    assert page.color_hint.isHidden() is True
    page.brightness.slider.setValue(7)
    page.speed.slider.setValue(4)

    page._chips[1].click()
    assert page._profile == 1
    assert page.color_edit.text() == "#FF0000"
    page._chips[0].click()
    assert page._profile == 0
    assert page.color_edit.text() == "#00FF00"
    assert page.brightness.value() == 7
    assert page.speed.value() == 4

    page.apply_button.click()
    assert wait_until(
        qapp,
        lambda: (
            not window._busy
            and service.last_state is not None
            and service.last_state.led.states[0].color == (0, 255, 0)
        ),
    )

    assert bytes(transport.memory[LED_ADDRESS_BASE : LED_ADDRESS_BASE + 7]) == bytes([0, 255, 0, 2, 2, 1, 4])
    assert service.last_state is not None
    assert service.last_state.led.states[0].brightness == 7
    assert service.last_state.led.states[0].speed == 4
    assert page._draft() is None
    assert window.banner.kind == "success"
    assert window.banner.message.text() == "Подсветка записана и проверена."


def test_backups_save_and_restore(make_window, qapp: QApplication) -> None:
    window, service, transport = make_window()
    assert wait_until(qapp, lambda: window._connected and not window._busy)
    page = window.presets_page

    window.overview.backup_button.click()
    assert wait_until(qapp, lambda: not window._busy and window.presets_page.table.rowCount() == 1)
    path = page._paths[0]
    assert path.name.startswith("preset_")
    assert path.is_file()
    assert page.table.item(0, 1).text() == "Полный пресет"
    assert page.save_button.isEnabled()

    block = PROFILE_ADDRESSES[0] + 2
    dpi_raw = bytes(transport.memory[block : block + 32])
    led_raw = bytes(transport.memory[LED_ADDRESS_BASE : LED_ADDRESS_BASE + 7])

    transport.memory[block : block + 32] = bytes(32)
    transport.memory[LED_ADDRESS_BASE : LED_ADDRESS_BASE + 7] = bytes([1, 2, 3, 4, 5, 6, 7])
    page.restore_path(path, confirm=False)
    assert wait_until(
        qapp,
        lambda: (
            not window._busy
            and bytes(transport.memory[block : block + 32]) == dpi_raw
            and bytes(transport.memory[LED_ADDRESS_BASE : LED_ADDRESS_BASE + 7]) == led_raw
        ),
    )
    assert window.banner.kind == "success"
    assert service.last_state is not None
    assert service.last_state.dpi.stages[0].x_dpi == 200
    assert service.last_state.led.states[0].brightness == 5

    dpi_backup = BackupStore(window._backup_dir).save_dpi(0, dpi_raw)
    transport.memory[block + 2 : block + 8] = bytes([1, 40, 0, 40, 0, 0])
    page.reload()
    assert dpi_backup in page._paths
    page.restore_path(dpi_backup, confirm=False)
    assert wait_until(
        qapp,
        lambda: not window._busy and bytes(transport.memory[block : block + 32]) == dpi_raw,
    )
    assert service.last_state is not None
    assert service.last_state.dpi.stages[0].x_dpi == 200


def test_dry_run_toggle_reconnects(make_window, qapp: QApplication) -> None:
    transport = FakeTransport()
    holder: dict[str, DeviceService] = {}
    calls: list[int] = []

    def service_factory(backup_dir: Path) -> DeviceService:
        def factory() -> Mouse:
            calls.append(1)
            transport.dry_run = bool(holder["service"].dry_run)
            return Mouse(transport=transport, backup_dir=backup_dir)

        service = DeviceService(factory, dry_run=False)
        holder["service"] = service
        return service

    window, service, _transport = make_window(transport=transport, service_factory=service_factory)
    assert wait_until(qapp, lambda: window._connected and not window._busy and len(calls) == 1)

    window.navigate(5)
    checkbox = window.about_page.dry_run
    assert checkbox.isChecked() is False
    checkbox.setChecked(True)
    assert service.dry_run is True
    assert window.banner.kind == "warning"
    assert "Включён режим dry-run" in window.banner.message.text()
    assert wait_until(qapp, lambda: window._connected and not window._busy and len(calls) == 2)
    assert transport.dry_run is True
    assert window.status_pill.text.text() == "Подключено"
    assert window.banner.kind == "warning"
    assert window.banner.isVisible()

    checkbox.setChecked(False)
    assert service.dry_run is False
    assert window.banner.kind == "info"
    assert wait_until(qapp, lambda: window._connected and not window._busy and len(calls) == 3)
    assert transport.dry_run is False
    assert window.status_pill.text.text() == "Подключено"


def test_offline_error_banner(make_window, qapp: QApplication) -> None:
    def service_factory(_backup_dir: Path) -> DeviceService:
        def factory() -> Mouse:
            raise DeviceNotFoundError("X-39 PRO not found")

        return DeviceService(factory)

    window, _service, _transport = make_window(service_factory=service_factory)
    assert wait_until(
        qapp,
        lambda: not window._busy and window.banner.kind == "error" and window.banner.isVisible(),
    )

    assert window.status_pill.text.text() == "Отключено"
    assert window.busy_label.text() == "Ожидание мыши"
    text = window.banner.message.text()
    assert "X-39 PRO not found" in text
    assert "Check that the mouse is connected" in text
    assert window.overview.tile_connection.value.text() == "Не в сети"
    assert window.refresh_button.isEnabled() is True

    window.banner.close_button.click()
    assert window.banner.isVisible() is False


def test_cli_registers_gui_and_reports_missing_pyside(monkeypatch, capsys) -> None:
    args = build_parser().parse_args(["gui"])
    assert args.command == "gui"
    args = build_parser().parse_args(["--dry-run", "gui"])
    assert args.dry_run is True
    assert args.command == "gui"

    import x39ctl.gui as gui_package

    seen: list[list[str] | None] = []

    def fake_main(argv=None):
        seen.append(list(argv) if argv is not None else None)
        return 0

    monkeypatch.setattr(gui_package, "main", fake_main)
    assert main(["--dry-run", "gui"]) == 0
    assert seen == [["--dry-run"]]
    assert capsys.readouterr().err == ""

    def missing(argv=None):
        raise ModuleNotFoundError("No module named 'PySide6'", name="PySide6")

    monkeypatch.setattr(gui_package, "main", missing)
    assert main(["gui"]) == 1
    captured = capsys.readouterr()
    assert "PySide6" in captured.err
    assert "x39ctl[gui]" in captured.err


def test_macros_page_lists_buttons_and_assignments(make_window, qapp: QApplication) -> None:
    window, service, _transport = make_window()
    assert wait_until(qapp, lambda: window._connected and not window._busy and service.last_state is not None)
    page = window.macros_page
    assert page.button_table.rowCount() == 20
    assert page.button_table.horizontalHeaderItem(1).text() == "Сейчас делает"
    assert page.button_table.item(0, 0).text() == "Основная 1"
    assert page.button_table.item(0, 0).toolTip() == "Основная 1 \u00b7 левый клик"
    assert page.button_table.item(0, 1).text() == "левый клик"
    assert page.button_table.item(3, 0).text() == "Основная 4"
    assert page.button_table.item(3, 1).text() == "кнопка Fire"
    assert page.button_table.item(4, 0).text() == "Основная 5"
    assert page.button_table.item(4, 1).text() == "DPI +"
    assert page.button_table.item(5, 0).text() == "Основная 6"
    assert page.button_table.item(18, 0).text() == "Доп. 1"
    assert page.button_table.item(18, 0).toolTip() == "Доп. 1 \u00b7 прокрутка вверх (колесо)"
    assert page.button_table.item(19, 0).text() == "Доп. 2"
    assert page.button_table.item(19, 0).toolTip() == "Доп. 2 \u00b7 прокрутка вниз (колесо)"
    assert page.save_button.text() == "Сохранить и назначить"
    page.save_button.flash_success()
    assert page.save_button.text() == "\u2713 Готово"
    page.save_button.reset_feedback()
    assert page.save_button.text() == "Сохранить и назначить"
    assert page.selected_button == "main:1"
    assert page.selected_slot is None
    assert page.button_title.text() == "Основная 1 \u00b7 левый клик"
    assert page.editor_state.text() == "Макроса пока нет"
    assert page.editor_state.property("kind") == "neutral"
    assert page.editor_state.property("role") == "status-tag"
    assert page.save_button.isEnabled() is False
    assert page.unbind_button.isEnabled() is False
    assert page.binding_status.text() == "Профиль 1 \u00b7 основная 1: левый клик"
    assert page.left_warning.isHidden() is False

    page.button_table.setCurrentCell(3, 0)
    assert page.selected_button == "main:4"
    assert page.button_title.text() == "Основная 4 \u00b7 кнопка Fire"
    assert page.binding_status.text() == "Профиль 1 \u00b7 основная 4: кнопка Fire"
    assert page.left_warning.isHidden() is True
    assert page.editor.toPlainText() == ""

    assert page.select_button("s5") is True
    assert page.selected_button == "side:5"
    assert page.button_table.currentRow() == 10
    assert page.binding_status.text() == "Профиль 1 \u00b7 боковая 5: клавиша 5"
    assert page.left_warning.isHidden() is True
    assert page.select_button("nope") is False


def test_macros_page_save_and_restore_assigns_button(make_window, qapp: QApplication) -> None:
    window, service, transport = make_window()
    assert wait_until(qapp, lambda: window._connected and not window._busy and service.last_state is not None)
    page = window.macros_page

    page.select_button("main:4")
    page.editor.setPlainText("1:1:0\n1:1:1")
    assert page._dirty is True
    assert page.editor_state.text() == "Новый \u00b7 2 события"
    assert page.editor_state.property("kind") == "accent"
    assert page.save_button.isEnabled() is True
    page.save_button.click()
    assert wait_until(
        qapp,
        lambda: (
            not window._busy
            and service.last_state is not None
            and service.last_state.macros.maps[0].binding_at(4).slot == 1
        ),
    )
    state = service.last_state
    assert state is not None
    assert state.macros.slots[0].events == (MacroEvent(1, 1, 0), MacroEvent(1, 1, 1))
    main4_entry = PROFILE_ADDRESSES[0] + BUTTON_TABLE_OFFSET + 4 * 3
    assert bytes(transport.memory[main4_entry : main4_entry + 4]) == bytes((0x91, 0, 1, 0))
    assert window.banner.kind == "success"
    assert (
        "основная 4: макрос сохранён и назначен (2 события, повтор \u00d71)" in window.banner.message.text()
    )
    assert page._dirty is False
    assert page.selected_slot == 1
    assert page.editor_state.text() == "2 события"
    assert page.editor_state.property("kind") == "success"
    assert page.save_button.text() == "\u2713 Сохранено"
    page.save_button.reset_feedback()
    assert page.save_button.text() == "Сохранить и назначить"
    assert (
        page.binding_status.text()
        == "Профиль 1 \u00b7 основная 4: Макрос \u00b7 2 события \u00b7 ячейка 1 из 20"
    )
    assert page.button_table.item(3, 1).text() == "Макрос \u00b7 2 события"
    assert page.button_table.item(3, 1).toolTip() == "Макрос в ячейке 1 из 20 \u2014 повтор \u00d71"
    assert page.button_table.item(3, 1).font().bold() is True
    assert page.button_table.item(0, 1).toolTip() == "Заводская функция"
    assert page.button_table.item(0, 1).font().bold() is False
    assert page.button_table.item(0, 1).data(Qt.ItemDataRole.ForegroundRole) is None
    assert page.save_button.isEnabled() is False
    assert page.unbind_button.isEnabled() is True

    # Changing only the repeat count can be saved without touching the blocks.
    page.loops_spin.setValue(2)
    assert page.save_button.isEnabled() is True
    assert page.editor_state.text() == "Не сохранено \u00b7 2 события"
    assert page.editor_state.property("kind") == "warning"
    page.save_button.click()
    assert wait_until(
        qapp,
        lambda: (
            not window._busy
            and service.last_state is not None
            and service.last_state.macros.maps[0].binding_at(4).loops == 2
        ),
    )
    assert bytes(transport.memory[main4_entry : main4_entry + 4]) == bytes((0x91, 0, 2, 0))
    assert page.binding_status.text() == (
        "Профиль 1 \u00b7 основная 4: Макрос \u00b7 2 события \u00b7 повтор \u00d72 \u00b7 ячейка 1 из 20"
    )

    # A second button gets the next free cell instead of overwriting the first macro.
    page.select_button("main:5")
    page.editor.setPlainText("129:1:0\n1:1:0")
    page.save_button.click()
    assert wait_until(
        qapp,
        lambda: (
            not window._busy
            and service.last_state is not None
            and service.last_state.macros.maps[0].binding_at(5).slot == 2
        ),
    )
    main5_entry = PROFILE_ADDRESSES[0] + BUTTON_TABLE_OFFSET + 4 * 4
    assert bytes(transport.memory[main5_entry : main5_entry + 4]) == bytes((0x91, 1, 1, 0))
    assert service.last_state.macros.maps[0].binding_at(4).slot == 1

    # Restoring main 5 frees its cell and leaves main 4's macro untouched.
    page.unbind_button.click()
    assert wait_until(
        qapp,
        lambda: (
            not window._busy
            and service.last_state is not None
            and service.last_state.macros.maps[0].binding_at(5).kind == "function"
        ),
    )
    assert bytes(transport.memory[main5_entry : main5_entry + 4]) == DEFAULT_BUTTON_ENTRIES[4]
    assert service.last_state.macros.slots[1].is_empty is True
    assert service.last_state.macros.maps[0].binding_at(4).slot == 1
    assert window.banner.kind == "success"
    assert "основная 5: возвращена заводская функция" in window.banner.message.text()
    assert page.binding_status.text() == "Профиль 1 \u00b7 основная 5: DPI +"

    page.select_button("main:4")
    page.unbind_button.click()
    assert wait_until(
        qapp,
        lambda: (
            not window._busy
            and service.last_state is not None
            and service.last_state.macros.maps[0].binding_at(4).kind == "function"
        ),
    )
    assert bytes(transport.memory[main4_entry : main4_entry + 4]) == DEFAULT_BUTTON_ENTRIES[3]
    assert service.last_state.macros.slots[0].is_empty is True
    assert window.banner.kind == "success"


def test_macros_page_assigns_numeric_side_button(make_window, qapp: QApplication) -> None:
    window, service, transport = make_window()
    assert wait_until(qapp, lambda: window._connected and not window._busy and service.last_state is not None)
    page = window.macros_page

    page.select_button("side:5")
    page.editor.setPlainText("1:1:0\n1:1:1")
    page.loops_spin.setValue(2)
    page.save_button.click()
    assert wait_until(
        qapp,
        lambda: (
            not window._busy
            and service.last_state is not None
            and service.last_state.macros.maps[0].binding_at("s5").slot == 1
        ),
    )
    side_entry = PROFILE_ADDRESSES[0] + SIDE_TABLE_OFFSET + 4 * 4
    main_entry = PROFILE_ADDRESSES[0] + BUTTON_TABLE_OFFSET + 4 * 4
    assert bytes(transport.memory[side_entry : side_entry + 4]) == bytes((0x91, 0, 2, 0))
    # The main entry 5 (DPI +) must stay intact.
    assert bytes(transport.memory[main_entry : main_entry + 4]) == DEFAULT_BUTTON_ENTRIES[4]
    assert "боковая 5: макрос сохранён и назначен (2 события, повтор \u00d72)" in window.banner.message.text()
    assert page.binding_status.text() == (
        "Профиль 1 \u00b7 боковая 5: Макрос \u00b7 2 события \u00b7 повтор \u00d72 \u00b7 ячейка 1 из 20"
    )
    assert page.button_table.item(10, 1).text() == "Макрос \u00b7 2 события \u00b7 повтор \u00d72"
    assert page.button_table.item(10, 1).toolTip() == "Макрос в ячейке 1 из 20 \u2014 повтор \u00d72"

    page.unbind_button.click()
    assert wait_until(
        qapp,
        lambda: (
            not window._busy
            and service.last_state is not None
            and service.last_state.macros.maps[0].binding_at("s5").kind == "function"
        ),
    )
    assert bytes(transport.memory[side_entry : side_entry + 4]) == DEFAULT_BUTTON_ENTRIES[10]
    assert bytes(transport.memory[main_entry : main_entry + 4]) == DEFAULT_BUTTON_ENTRIES[4]


def test_macros_page_skips_busy_cells_and_keeps_shared_macros(make_window, qapp: QApplication) -> None:
    fake = FakeTransport()
    # Cell 1 already holds a macro that no button points at: it must not be overwritten.
    orphan = MacroBlock.from_events((MacroEvent(129, 1, 0), MacroEvent(1, 1, 0)))
    slot1 = macro_slot_address(1)
    fake.memory[slot1 : slot1 + len(orphan.to_bytes())] = orphan.to_bytes()
    window, service, transport = make_window(transport=fake)
    assert wait_until(qapp, lambda: window._connected and not window._busy and service.last_state is not None)
    page = window.macros_page

    page.select_button("main:4")
    page.editor.setPlainText("1:1:0\n1:1:1")
    page.save_button.click()
    assert wait_until(
        qapp,
        lambda: (
            not window._busy
            and service.last_state is not None
            and service.last_state.macros.maps[0].binding_at(4).slot == 2
        ),
    )
    assert service.last_state.macros.slots[0].events == orphan.events

    # Point main 5 at the same cell behind the page's back, then refresh.
    main5_entry = PROFILE_ADDRESSES[0] + BUTTON_TABLE_OFFSET + 4 * 4
    transport.memory[main5_entry : main5_entry + 4] = bytes((0x91, 1, 1, 0))
    service.run(read_state, lambda result: service.publish(result), label="Refreshing...")
    assert wait_until(
        qapp,
        lambda: service.last_state is not None and service.last_state.macros.maps[0].binding_at(5).slot == 2,
    )
    page.select_button("main:5")
    assert page.editor.toPlainText() == "1:1:0\n1:1:1"

    # Restoring main 5 must keep the shared cell because main 4 still uses it.
    page.unbind_button.click()
    assert wait_until(
        qapp,
        lambda: (
            not window._busy
            and service.last_state is not None
            and service.last_state.macros.maps[0].binding_at(5).kind == "function"
        ),
    )
    assert service.last_state.macros.slots[1].events == (MacroEvent(1, 1, 0), MacroEvent(1, 1, 1))
    assert service.last_state.macros.maps[0].binding_at(4).slot == 2

    # Once the last user is restored, the cell is cleared and can be reused.
    page.select_button("main:4")
    page.unbind_button.click()
    assert wait_until(
        qapp,
        lambda: (
            not window._busy
            and service.last_state is not None
            and service.last_state.macros.maps[0].binding_at(4).kind == "function"
        ),
    )
    assert service.last_state.macros.slots[1].is_empty is True
    page.editor.setPlainText("129:1:0\n1:1:0")
    page.save_button.click()
    assert wait_until(
        qapp,
        lambda: (
            not window._busy
            and service.last_state is not None
            and service.last_state.macros.maps[0].binding_at(4).slot == 2
        ),
    )


def test_macros_page_reports_when_all_cells_are_used(make_window, qapp: QApplication) -> None:
    fake = FakeTransport()
    block = MacroBlock.from_events((MacroEvent(1, 1, 0),)).to_bytes()
    for slot in range(1, MACRO_SLOT_COUNT + 1):
        address = macro_slot_address(slot)
        fake.memory[address : address + len(block)] = block
    window, service, _transport = make_window(transport=fake)
    assert wait_until(qapp, lambda: window._connected and not window._busy and service.last_state is not None)
    page = window.macros_page

    page.select_button("main:4")
    page.editor.setPlainText("129:1:0\n1:1:0")
    page.save_button.click()
    assert window.banner.kind == "error"
    assert "Все 20 ячеек памяти макросов заняты" in window.banner.message.text()
    assert not window._busy
    assert service.last_state.macros.maps[0].binding_at(4).kind == "function"
    assert page._dirty is True


def test_macros_page_validation_import_clear_apply_and_backup(
    make_window, qapp: QApplication, tmp_path: Path
) -> None:
    window, service, _transport = make_window()
    assert wait_until(qapp, lambda: window._connected and not window._busy and service.last_state is not None)
    page = window.macros_page

    page.editor.setPlainText("1:2")
    assert page.save_button.isEnabled() is True
    page.save_button.click()
    assert window.banner.kind == "error"
    assert "строка 1" in window.banner.message.text()
    assert not window._busy

    msmacro = tmp_path / "combo.MSMACRO"
    msmacro.write_text(
        "[Setting]\nMap_0=132\nDataL_0=40\nDataH_0=0\nMap_1=1\nDataL_1=1\nDataH_1=0\n",
        encoding="utf-8",
    )
    page.select_button("main:4")
    page.import_msmacro(msmacro)
    assert page.editor.toPlainText() == "132:40:0\n1:1:0"
    assert page._dirty is True
    assert window.banner.kind == "info"
    assert "Загружено событий: 2" in window.banner.message.text()
    assert "Сохранить и назначить" in window.banner.message.text()

    page.save_macro()
    assert wait_until(
        qapp,
        lambda: (
            not window._busy
            and service.last_state is not None
            and service.last_state.macros.slots[0].events == (MacroEvent(132, 40, 0), MacroEvent(1, 1, 0))
            and service.last_state.macros.maps[0].binding_at(4).slot == 1
        ),
    )
    assert window.banner.kind == "success"

    # Clear blocks empties the editor without writing; nothing is saved until Save & assign.
    page.clear_button.click()
    assert page.block_list.count() == 0
    assert page.editor.toPlainText() == ""
    assert page._dirty is True
    assert page.save_button.isEnabled() is False
    assert page.editor_state.text() == "Не сохранено \u00b7 0 событий"
    assert page.editor_state.property("kind") == "warning"
    assert service.last_state.macros.slots[0].events == (
        MacroEvent(132, 40, 0),
        MacroEvent(1, 1, 0),
    )

    page.apply_button.click()
    assert wait_until(
        qapp,
        lambda: (
            not window._busy and window.banner.message.text().startswith("Все карты, подсветка и макросы")
        ),
    )
    assert window.banner.kind == "success"

    page.backup_button.click()
    assert wait_until(
        qapp,
        lambda: (
            not window._busy
            and window.banner.message.text().startswith("Карты кнопок и макросы сохранены в ")
            and list(window._backup_dir.glob("macros_*.json"))
        ),
    )


def test_macro_block_editor_adds_edits_reorders_and_saves(make_window, qapp: QApplication) -> None:
    window, service, _transport = make_window()
    assert wait_until(qapp, lambda: window._connected and not window._busy and service.last_state is not None)
    page = window.macros_page

    assert page.select_button("main:5") is True
    assert page.block_list.count() == 0
    assert page.save_button.isEnabled() is False
    assert page.edit_button.isEnabled() is False
    assert page.delete_button.isEnabled() is False
    assert page.raw_panel.isHidden() is True

    # Add a left click with a 50 ms hold: down, delay, up.
    def accept_mouse(dialog) -> bool:
        assert dialog.kind == "mouse"
        dialog.target_combo.setCurrentIndex(dialog.target_combo.findData(1))
        dialog.action_combo.setCurrentIndex(dialog.action_combo.findData("click"))
        dialog.hold_spin.setValue(50)
        return True

    page._exec_block_dialog = accept_mouse  # type: ignore[method-assign]
    page.add_mouse_button.click()
    assert page.block_list.events() == [
        MacroEvent(129, 1, 0),
        MacroEvent(6, 5, 0),
        MacroEvent(1, 1, 0),
    ]
    assert page._dirty is True
    assert page.save_button.isEnabled() is True
    assert page.editor.toPlainText() == "129:1:0\n6:5:0\n1:1:0"
    assert page.editor_state.text() == "Новый \u00b7 3 события"
    assert page.editor_state.property("kind") == "accent"
    assert page.block_list.current_row() == 2

    # Add the ordinary keyboard key X (usage 0x1B): down, up.
    def accept_key(dialog) -> bool:
        assert dialog.kind == "key"
        dialog.target_combo.setCurrentIndex(dialog.target_combo.findData(0x1B))
        dialog.action_combo.setCurrentIndex(dialog.action_combo.findData("click"))
        dialog.hold_spin.setValue(0)
        return True

    page._exec_block_dialog = accept_key  # type: ignore[method-assign]
    page.add_key_button.click()
    assert page.block_list.count() == 5
    assert page.block_list.events()[3:] == [MacroEvent(132, 27, 0), MacroEvent(4, 27, 0)]

    # Add a mouse move with signed coordinates.
    def accept_move(dialog) -> bool:
        assert dialog.kind == "move"
        dialog.x_spin.setValue(30)
        dialog.y_spin.setValue(-15)
        return True

    page._exec_block_dialog = accept_move  # type: ignore[method-assign]
    page.add_move_button.click()
    assert page.block_list.events()[-1] == MacroEvent(2, 30, 241)
    assert page.editor.toPlainText().splitlines()[-1] == "2:30:241"

    # Add a 120 ms delay.
    def accept_delay(dialog) -> bool:
        assert dialog.kind == "delay"
        dialog.ms_spin.setValue(120)
        return True

    page._exec_block_dialog = accept_delay  # type: ignore[method-assign]
    page.add_delay_button.click()
    assert page.block_list.events()[-1] == MacroEvent(6, 12, 0)
    assert page.block_list.count() == 7

    # Double-click (editRequested) on the delay block opens the delay editor.
    delay_row = 6

    def edit_delay(dialog) -> bool:
        assert dialog.kind == "delay"
        assert dialog.ms_spin.value() == 120
        dialog.ms_spin.setValue(250)
        return True

    page._exec_block_dialog = edit_delay  # type: ignore[method-assign]
    page.block_list.editRequested.emit(delay_row)
    assert page.block_list.events()[delay_row] == MacroEvent(6, 25, 0)
    assert "6:25:0" in page.editor.toPlainText()

    # Double-click on the mouse move block edits X/Y distances.
    move_row = 5

    def edit_move(dialog) -> bool:
        assert dialog.kind == "move"
        assert (dialog.x_spin.value(), dialog.y_spin.value()) == (30, -15)
        dialog.x_spin.setValue(-20)
        dialog.y_spin.setValue(0)
        return True

    page._exec_block_dialog = edit_move  # type: ignore[method-assign]
    page.block_list.editRequested.emit(move_row)
    assert page.block_list.events()[move_row] == MacroEvent(2, 236, 0)

    # A cancelled dialog leaves the blocks untouched.
    page._exec_block_dialog = lambda _dialog: False  # type: ignore[method-assign]
    before = page.block_list.events()
    page.block_list.editRequested.emit(move_row)
    page.add_delay_button.click()
    assert page.block_list.events() == before

    # Move the delay up above the mouse move.
    page.block_list.select_row(delay_row)
    assert page.up_button.isEnabled() is True
    assert page.down_button.isEnabled() is False
    page.up_button.click()
    events = page.block_list.events()
    assert events[5] == MacroEvent(6, 25, 0)
    assert events[6] == MacroEvent(2, 236, 0)
    assert page.block_list.current_row() == 5

    # Delete the key-up block (row 4).
    page.block_list.select_row(4)
    page.delete_button.click()
    expected = (
        MacroEvent(129, 1, 0),
        MacroEvent(6, 5, 0),
        MacroEvent(1, 1, 0),
        MacroEvent(132, 27, 0),
        MacroEvent(6, 25, 0),
        MacroEvent(2, 236, 0),
    )
    assert tuple(page.block_list.events()) == expected
    assert page.editor.toPlainText() == "129:1:0\n6:5:0\n1:1:0\n132:27:0\n6:25:0\n2:236:0"
    assert page.block_list.current_row() == 4

    # Raw events view is an optional toggle over the same data.
    page.raw_toggle.click()
    assert page.raw_panel.isHidden() is False
    assert page.editor.isEnabled() is True
    page.raw_toggle.click()
    assert page.raw_panel.isHidden() is True

    page.save_button.click()
    assert wait_until(
        qapp,
        lambda: (
            not window._busy
            and service.last_state is not None
            and service.last_state.macros.maps[0].binding_at(5).slot == 1
        ),
    )
    assert service.last_state.macros.slots[0].events == expected
    assert page._dirty is False
    assert page.save_button.isEnabled() is False
    assert page.editor_state.text() == "6 событий"
    assert page.editor_state.property("kind") == "success"
    assert page.button_table.item(4, 1).text() == "Макрос \u00b7 6 событий"
    assert window.banner.kind == "success"
    assert (
        "основная 5: макрос сохранён и назначен (6 событий, повтор \u00d71)" in window.banner.message.text()
    )


def test_macro_raw_mode_syncs_blocks_and_reports_errors(make_window, qapp: QApplication) -> None:
    window, service, _transport = make_window()
    assert wait_until(qapp, lambda: window._connected and not window._busy and service.last_state is not None)
    page = window.macros_page

    page.editor.setPlainText("129:1:0\n6:10:0\n1:1:0\n132:27:0")
    assert page.block_list.count() == 4
    assert page.block_list.events() == [
        MacroEvent(129, 1, 0),
        MacroEvent(6, 10, 0),
        MacroEvent(1, 1, 0),
        MacroEvent(132, 27, 0),
    ]
    assert page._dirty is True
    assert page.raw_error_label.isHidden() is True

    page.editor.setPlainText("129:1:0\nbogus")
    assert page.raw_error_label.isHidden() is False
    assert "строка 2" in page.raw_error_label.text()
    assert page.editor_state.text() == "Неверный сырой текст"
    assert page.editor_state.property("kind") == "danger"
    # The last valid blocks stay on screen until the text parses again.
    assert page.block_list.count() == 4
    page.save_button.click()
    assert window.banner.kind == "error"
    assert "строка 2" in window.banner.message.text()
    assert not window._busy

    page.editor.setPlainText("132:27:0\n4:27:0")
    assert page.raw_error_label.isHidden() is True
    assert page.block_list.events() == [MacroEvent(132, 27, 0), MacroEvent(4, 27, 0)]
    assert page.editor_state.text() == "Новый \u00b7 2 события"
    assert page.editor_state.property("kind") == "accent"


def test_macro_block_list_ctrl_arrows_reorder_blocks(make_window, qapp: QApplication) -> None:
    from PySide6.QtTest import QTest

    window, service, _transport = make_window()
    assert wait_until(qapp, lambda: window._connected and not window._busy and service.last_state is not None)
    page = window.macros_page
    page.select_button("main:4")
    page.editor.setPlainText("129:1:0\n6:10:0\n1:1:0")
    assert page.block_list.count() == 3
    page.block_list.select_row(1)

    # Ctrl+Down swaps the selected block with the one below and keeps it selected.
    QTest.keyClick(page.block_list, Qt.Key.Key_Down, Qt.KeyboardModifier.ControlModifier)
    assert page.block_list.events() == [
        MacroEvent(129, 1, 0),
        MacroEvent(1, 1, 0),
        MacroEvent(6, 10, 0),
    ]
    assert page.block_list.current_row() == 2
    assert page.editor.toPlainText() == "129:1:0\n1:1:0\n6:10:0"
    assert page._dirty is True
    assert page.editor_state.text() == "Новый \u00b7 3 события"
    assert page.editor_state.property("kind") == "accent"

    # Ctrl+Down at the last block is ignored.
    QTest.keyClick(page.block_list, Qt.Key.Key_Down, Qt.KeyboardModifier.ControlModifier)
    assert page.block_list.current_row() == 2
    assert page.block_list.events()[-1] == MacroEvent(6, 10, 0)

    # Ctrl+Up moves the block back up and rewrites the raw editor text.
    QTest.keyClick(page.block_list, Qt.Key.Key_Up, Qt.KeyboardModifier.ControlModifier)
    assert page.block_list.events() == [
        MacroEvent(129, 1, 0),
        MacroEvent(6, 10, 0),
        MacroEvent(1, 1, 0),
    ]
    assert page.block_list.current_row() == 1
    assert page.editor.toPlainText() == "129:1:0\n6:10:0\n1:1:0"

    # Ctrl+Up at the first block is ignored.
    page.block_list.select_row(0)
    QTest.keyClick(page.block_list, Qt.Key.Key_Up, Qt.KeyboardModifier.ControlModifier)
    assert page.block_list.current_row() == 0
    assert page.block_list.events()[0] == MacroEvent(129, 1, 0)

    # Plain arrow keys still navigate without reordering.
    QTest.keyClick(page.block_list, Qt.Key.Key_Down)
    assert page.block_list.current_row() == 1
    assert page.block_list.events() == [
        MacroEvent(129, 1, 0),
        MacroEvent(6, 10, 0),
        MacroEvent(1, 1, 0),
    ]
    assert (
        page.block_hint.text()
        == "Enter \u2014 изменить \u00b7 Del \u2014 удалить \u00b7 Ctrl+\u2191/\u2193 \u2014 сдвинуть \u00b7 перетаскивание \u2014 порядок"
    )


def test_macros_page_empty_macro_binding_and_no_device_states(make_window, qapp: QApplication) -> None:
    from x39ctl.gui.page_macros import MacrosPage

    fake = FakeTransport()
    # Main 3 is bound to cell 5 (all 0xFF, unprogrammed) with repeat 2.
    main3_entry = PROFILE_ADDRESSES[0] + BUTTON_TABLE_OFFSET + 4 * 2
    fake.memory[main3_entry : main3_entry + 4] = bytes((0x91, 4, 2, 0))
    window, service, _transport = make_window(transport=fake)
    assert wait_until(qapp, lambda: window._connected and not window._busy and service.last_state is not None)
    page = window.macros_page

    page.select_button("main:3")
    assert page.editor_state.text() == "Пустой макрос"
    assert page.editor_state.property("kind") == "neutral"
    assert page.button_table.item(2, 1).text() == "Пустой макрос \u00b7 повтор \u00d72"
    assert page.button_table.item(2, 1).toolTip() == "Макрос в ячейке 5 из 20 \u2014 повтор \u00d72"
    assert page.binding_status.text() == (
        "Профиль 1 \u00b7 основная 3: Пустой макрос \u00b7 повтор \u00d72 \u00b7 ячейка 5 из 20"
    )

    offline = MacrosPage(service)
    assert offline.editor_state.text() == "Нет устройства"
    assert offline.editor_state.property("kind") == "danger"
    assert offline.editor_state.property("role") == "status-tag"
    assert offline.editor_state.focusPolicy() == Qt.FocusPolicy.NoFocus
    assert offline.button_table.item(0, 0).text() == "Основная 1"
    assert offline.button_table.item(0, 0).toolTip() == "Основная 1 \u00b7 левый клик"
    offline.deleteLater()


def test_macro_unsaved_edits_survive_switching_buttons(make_window, qapp: QApplication) -> None:
    window, service, transport = make_window()
    assert wait_until(qapp, lambda: window._connected and not window._busy and service.last_state is not None)
    page = window.macros_page
    main4_entry = PROFILE_ADDRESSES[0] + BUTTON_TABLE_OFFSET + 4 * 3

    page.select_button("main:4")
    page.editor.setPlainText("129:1:0\n6:10:0\n1:1:0")
    assert page.editor_state.text() == "Новый \u00b7 3 события"
    assert page.editor_state.property("kind") == "accent"

    # Switching away keeps the draft visible in the table and does not write to the mouse.
    page.select_button("side:5")
    assert page.editor_state.text() == "Макроса пока нет"
    assert page.editor_state.property("kind") == "neutral"
    draft_item = page.button_table.item(3, 1)
    assert draft_item.text() == "Не сохранено \u00b7 3 события"
    assert draft_item.data(Qt.ItemDataRole.ForegroundRole) == QColor(theme.YELLOW)
    assert draft_item.font().bold() is True
    assert "Не попадут в мышь" in draft_item.toolTip()
    assert bytes(transport.memory[main4_entry : main4_entry + 4]) == DEFAULT_BUTTON_ENTRIES[3]
    assert service.last_state.macros.maps[0].binding_at(4).kind == "function"

    # Returning restores the blocks and the warning state.
    page.select_button("main:4")
    assert page.block_list.events() == [
        MacroEvent(129, 1, 0),
        MacroEvent(6, 10, 0),
        MacroEvent(1, 1, 0),
    ]
    assert page.editor.toPlainText() == "129:1:0\n6:10:0\n1:1:0"
    # Unbound button: still a new macro, but the table shows the pending draft.
    assert page.editor_state.text() == "Новый \u00b7 3 события"
    assert page.editor_state.property("kind") == "accent"
    assert page.save_button.isEnabled() is True
    assert page._dirty is True

    # Saving writes the macro once and drops the draft.
    page.save_button.click()
    assert wait_until(
        qapp,
        lambda: (
            not window._busy
            and service.last_state is not None
            and service.last_state.macros.maps[0].binding_at(4).slot == 1
        ),
    )
    assert (0, "main:4") not in page._drafts
    assert page.editor_state.text() == "3 события"
    assert page.editor_state.property("kind") == "success"
    assert page.button_table.item(3, 1).text() == "Макрос \u00b7 3 события"
    assert page.button_table.item(3, 1).data(Qt.ItemDataRole.ForegroundRole) == QColor("#7FE9CF")
    assert bytes(transport.memory[main4_entry : main4_entry + 4]) == bytes((0x91, 0, 1, 0))


def test_macro_drafts_are_kept_per_profile(make_window, qapp: QApplication) -> None:
    window, service, _transport = make_window()
    assert wait_until(qapp, lambda: window._connected and not window._busy and service.last_state is not None)
    page = window.macros_page
    page.select_button("main:4")
    page.editor.setPlainText("129:1:0\n1:1:0")
    assert page.editor_state.text() == "Новый \u00b7 2 события"

    # Another profile starts from the device state of that profile, without a draft.
    page.profile_combo.setCurrentIndex(1)
    assert page.editor_state.text() == "Макроса пока нет"
    assert page.button_table.item(3, 1).text() == "кнопка Fire"
    assert page.block_list.count() == 0

    # Each profile keeps its own draft.
    page.editor.setPlainText("129:2:0\n1:2:0")
    page.profile_combo.setCurrentIndex(0)
    assert page.block_list.events() == [MacroEvent(129, 1, 0), MacroEvent(1, 1, 0)]
    assert page.editor_state.text() == "Новый \u00b7 2 события"
    assert page.editor_state.property("kind") == "accent"
    assert page.button_table.item(3, 1).text() == "Не сохранено \u00b7 2 события"
    page.profile_combo.setCurrentIndex(1)
    assert page.block_list.events() == [MacroEvent(129, 2, 0), MacroEvent(1, 2, 0)]
    assert page.editor_state.text() == "Новый \u00b7 2 события"
    assert page.button_table.item(3, 1).text() == "Не сохранено \u00b7 2 события"
    assert set(page._drafts) == {(0, "main:4"), (1, "main:4")}
    assert service.last_state.macros.maps[0].binding_at(4).kind == "function"
    assert service.last_state.macros.maps[1].binding_at(4).kind == "function"


def test_macro_repeat_only_draft_survives_switching(make_window, qapp: QApplication) -> None:
    window, service, _transport = make_window()
    assert wait_until(qapp, lambda: window._connected and not window._busy and service.last_state is not None)
    page = window.macros_page
    page.select_button("main:4")
    page.editor.setPlainText("129:1:0\n1:1:0")
    page.save_button.click()
    assert wait_until(
        qapp,
        lambda: (
            not window._busy
            and service.last_state is not None
            and service.last_state.macros.maps[0].binding_at(4).slot == 1
        ),
    )

    page.loops_spin.setValue(4)
    assert page._dirty is False
    assert page._loops_touched is True
    assert page.editor_state.text() == "Не сохранено \u00b7 2 события"
    page.select_button("side:1")
    assert page.button_table.item(3, 1).text() == "Не сохранено \u00b7 2 события \u00b7 повтор \u00d74"

    page.select_button("main:4")
    assert page.loops_spin.value() == 4
    assert page._loops_touched is True
    assert page.editor_state.text() == "Не сохранено \u00b7 2 события"
    assert page.editor_state.property("kind") == "warning"
    assert page.save_button.isEnabled() is True
    assert page.block_list.events() == [MacroEvent(129, 1, 0), MacroEvent(1, 1, 0)]

    # A repeat value without any blocks or macro is not worth a draft.
    page.select_button("side:2")
    page.loops_spin.setValue(3)
    page.select_button("side:3")
    assert (0, "side:2") not in page._drafts


def test_macro_invalid_raw_text_is_discarded_and_disconnect_clears_drafts(
    make_window, qapp: QApplication
) -> None:
    window, service, _transport = make_window()
    assert wait_until(qapp, lambda: window._connected and not window._busy and service.last_state is not None)
    page = window.macros_page
    page.select_button("main:4")
    page.editor.setPlainText("129:1:0\nnot-an-event")
    assert page.editor_state.text() == "Неверный сырой текст"
    page.select_button("side:1")
    assert (0, "main:4") not in page._drafts
    assert page.button_table.item(3, 1).text() == "кнопка Fire"
    page.select_button("main:4")
    assert page.block_list.count() == 0
    assert page.editor_state.text() == "Макроса пока нет"
    assert page.raw_error_label.isHidden() is True

    page.editor.setPlainText("129:1:0\n1:1:0")
    page.select_button("side:1")
    assert (0, "main:4") in page._drafts
    window._set_connected(False)
    assert page._drafts == {}
    assert page.button_table.item(3, 1).text() == "\u2014"


def test_dpi_empty_placeholder_has_no_dpi_suffix(qapp: QApplication) -> None:
    from x39ctl.gui.dpi_widgets import DpiStageRow

    row = DpiStageRow(1)
    row.set_empty()
    assert row.x_spin.suffix() == ""
    assert row.y_spin.suffix() == ""
    assert row.x_spin.text() == "-"
    assert row.status.minimumWidth() == 104
    row.load((800, 800, True), selected=True)
    assert row.x_spin.suffix() == " DPI"
    assert row.x_spin.text() == "800 DPI"
    row.deleteLater()


def test_dpi_dirty_summary_distinguishes_stages_and_active_change(make_window, qapp: QApplication) -> None:
    window, service, _transport = make_window()
    assert wait_until(qapp, lambda: window._connected and not window._busy and service.last_state is not None)
    page = window.dpi_page

    # Untouched rows stay quiet; only the active row is tagged.
    active_rows = [row for row in page._rows if row.radio.isChecked()]
    assert len(active_rows) == 1
    assert active_rows[0].status.text() == "Активна"
    for row in page._rows:
        if row is not active_rows[0]:
            assert row.status.text() == ""

    page._rows[4].radio.click()
    assert page._rows[4].status.text() == "Станет активной"
    assert page.dirty_count.text() == "активная ступень изменена"
    page._rows[1].x_spin.setValue(1600)
    page._rows[2].x_spin.setValue(2000)
    assert page.dirty_count.text() == "Изменено ступеней: 2 \u00b7 активная ступень изменена"
    assert page._rows[1].status.text() == "Изменено"


def test_lighting_revert_visibility_invalid_colour_hint_and_empty_swatch(make_window, qapp) -> None:
    window, service, _transport = make_window()
    assert wait_until(qapp, lambda: window._connected and not window._busy and service.last_state is not None)
    page = window.lighting_page

    # Clean state: Revert is out of the way until there is something to discard.
    assert page.revert_button.isHidden() is True
    assert page.apply_button.isEnabled() is False
    device_color = page.color_edit.text()
    assert device_color == "#FF0000"
    assert page.color_hint.isHidden() is True

    page.color_edit.setText("#12")
    assert page.color_hint.isHidden() is False
    page.color_edit.setText("#112233")
    assert page.color_hint.isHidden() is True
    assert page.revert_button.isHidden() is False
    assert page.apply_button.isEnabled() is True

    page.revert_button.click()
    assert page.revert_button.isHidden() is True
    assert page.apply_button.isEnabled() is False
    assert page.color_edit.text() == device_color
    assert page._draft() is None


def test_presets_empty_state_and_theme_tokens(make_window, qapp: QApplication) -> None:
    window, _service, _transport = make_window()
    page = window.presets_page
    assert page.empty_state.isHidden() is False
    assert page.empty_title.text() == "Резервных копий пока нет"
    assert page.table.isHidden() is True

    css = theme.stylesheet()
    assert "QPlainTextEdit:focus" in css
    assert "QDoubleSpinBox:focus" in css
    assert "QListWidget {" in css
    assert "* {\n    outline: 0;" not in css
    assert theme.BG == "#0D0F13"
    assert theme.SURFACE == "#14171D"
    assert theme.CARD == "#171A21"
    assert theme.DIM == "#808999"
    assert theme.ACCENT == "#27D3A8"
    assert theme.ON_ACCENT == "#06231C"
    assert "#5B8CFF" not in css
    assert "#080D19" not in css
    assert theme.PALETTE[5] == "#01FFFF"


def test_block_dialog_builds_each_block_kind(qapp: QApplication) -> None:
    from x39ctl.gui.macro_widgets import BlockDialog, MacroBlockList, block_badge_icon

    # Editing a held keyboard key: down-only becomes click with a pause.
    key_dialog = BlockDialog("key", MacroEvent(132, 0x1B, 0))
    assert key_dialog.action_combo.currentData() == "down"
    assert key_dialog.hold_spin.isEnabled() is False
    assert key_dialog.events() == [MacroEvent(132, 27, 0)]
    key_dialog.action_combo.setCurrentIndex(key_dialog.action_combo.findData("up"))
    assert key_dialog.events() == [MacroEvent(4, 27, 0)]
    key_dialog.action_combo.setCurrentIndex(key_dialog.action_combo.findData("click"))
    assert key_dialog.hold_spin.isEnabled() is True
    key_dialog.hold_spin.setValue(30)
    assert key_dialog.events() == [
        MacroEvent(132, 27, 0),
        MacroEvent(6, 3, 0),
        MacroEvent(4, 27, 0),
    ]
    assert "Клавиша X: нажата" in key_dialog.preview_label.text()
    assert not key_dialog.grab().isNull()

    # Mouse buttons include a click, hold and release, plus unknown vendor codes.
    mouse_dialog = BlockDialog("mouse", MacroEvent(1, 2, 0))
    assert mouse_dialog.action_combo.currentData() == "up"
    assert mouse_dialog.events() == [MacroEvent(1, 2, 0)]
    mouse_dialog.action_combo.setCurrentIndex(mouse_dialog.action_combo.findData("click"))
    assert mouse_dialog.events() == [MacroEvent(129, 2, 0), MacroEvent(1, 2, 0)]
    unknown = BlockDialog("mouse", MacroEvent(129, 0x20, 0))
    assert unknown.target_combo.findData(0x20) >= 0
    assert unknown.events() == [MacroEvent(129, 0x20, 0)]

    # Delay dialog shows the stored 10 ms value and explains rounding.
    delay_dialog = BlockDialog("delay", MacroEvent(6, 25, 0))
    assert delay_dialog.ms_spin.value() == 250
    delay_dialog.ms_spin.setValue(123)
    assert delay_dialog.events() == [MacroEvent(6, 12, 0)]
    assert "округлено с 123 мс" in delay_dialog.preview_label.text()
    delay_dialog._set_delay(500)
    assert delay_dialog.events() == [MacroEvent(6, 50, 0)]

    # Move dialog edits signed X/Y in pixels.
    move_dialog = BlockDialog("move", MacroEvent(2, 255, 1))
    assert (move_dialog.x_spin.value(), move_dialog.y_spin.value()) == (-1, 1)
    move_dialog.x_spin.setValue(-128)
    move_dialog.y_spin.setValue(127)
    assert move_dialog.events() == [MacroEvent(2, 128, 127)]
    assert "X -128 px, Y +127 px" in move_dialog.preview_label.text()

    # Raw dialog keeps an unknown event verbatim.
    raw_dialog = BlockDialog("raw", MacroEvent(99, 5, 6))
    assert raw_dialog.events() == [MacroEvent(99, 5, 6)]
    raw_dialog.lo_spin.setValue(7)
    assert raw_dialog.events() == [MacroEvent(99, 7, 6)]
    assert "Сырое событие" in raw_dialog.preview_label.text()

    # The painted block list renders glyphs and rows without crashing.
    block_list = MacroBlockList()
    block_list.resize(360, 220)
    block_list.set_events(
        [
            MacroEvent(129, 1, 0),
            MacroEvent(132, 27, 0),
            MacroEvent(2, 20, 0),
            MacroEvent(6, 25, 0),
            MacroEvent(99, 0, 0),
        ]
    )
    block_list.show()
    block_list.select_row(3, flash=True)
    assert block_list.current_row() == 3
    assert not block_list.grab().isNull()
    assert not block_badge_icon("mouse").isNull()
    block_list.close()


def test_mouse_view_exposes_every_button_and_emits_clicks(qapp: QApplication) -> None:
    from PySide6.QtCore import QPoint
    from PySide6.QtTest import QTest

    from x39ctl.gui.painters import BUTTON_NAMES, MouseView

    view = MouseView()
    view.resize(250, 330)
    view.show()
    view.set_lighting((255, 0, 0), 0, 5, 5, enabled=True)
    view.set_profile(3)
    view.set_active_button("side:5")
    regions = view._regions()
    assert set(regions) == set(BUTTON_NAMES)
    assert len(regions) == 20
    assert not view.grab().isNull()

    clicked: list[str] = []
    view.buttonActivated.connect(clicked.append)
    scale, dx, dy = view._transform()
    center = regions["side:5"].center()
    point = QPoint(int(dx + center.x() * scale), int(dy + center.y() * scale))
    QTest.mouseClick(view, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, point)
    assert clicked == ["side:5"]
    view.close()


def test_toggle_switch_checks_and_paints(qapp: QApplication) -> None:
    from x39ctl.gui.widgets import ToggleSwitch

    toggle = ToggleSwitch()
    seen: list[bool] = []
    toggle.toggled.connect(seen.append)
    toggle.setChecked(True)
    assert toggle.isChecked() is True
    assert seen == [True]
    assert not toggle.grab().isNull()
    toggle.setChecked(False)
    assert seen == [True, False]


def test_overview_mouse_render_follows_lighting(make_window, qapp: QApplication) -> None:
    window, _service, _transport = make_window()
    assert wait_until(qapp, lambda: window._connected and not window._busy)
    overview = window.overview
    assert overview.mouse_view._enabled is True
    assert overview.mouse_view._profile == 1
    assert overview.mouse_view._mode_key == 0
    assert overview.device_name.text() == "Fake X-39 PRO"
    assert "профиль 1 из 5" in overview.device_caption.text()
    window.navigate(2)
    lighting = window.lighting_page
    assert lighting.preview_mouse._enabled is True
    assert lighting.preview_mouse._color == (255, 0, 0)


def test_reduced_motion_is_opt_in(monkeypatch: pytest.MonkeyPatch) -> None:
    from x39ctl.gui import painters

    monkeypatch.delenv("X39CTL_REDUCED_MOTION", raising=False)
    assert painters.animations_enabled() is True
    monkeypatch.setenv("X39CTL_REDUCED_MOTION", "1")
    assert painters.animations_enabled() is False
    monkeypatch.setenv("X39CTL_REDUCED_MOTION", "off")
    assert painters.animations_enabled() is True


def test_passive_mouse_view_ignores_clicks(qapp: QApplication) -> None:
    from PySide6.QtCore import QPoint
    from PySide6.QtTest import QTest

    from x39ctl.gui.painters import MouseView

    view = MouseView(interactive=False)
    view.resize(250, 340)
    view.show()
    qapp.processEvents()
    clicked: list[str] = []
    view.buttonActivated.connect(clicked.append)
    scale, dx, dy = view._transform()
    center = view._regions()["main:1"].center()
    point = QPoint(int(dx + center.x() * scale), int(dy + center.y() * scale))
    QTest.mouseClick(view, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, point)
    assert clicked == []
    assert view._active is None
    view.close()


def test_overview_mouse_click_opens_macro_binding(make_window, qapp: QApplication) -> None:
    window, _service, _transport = make_window()
    assert wait_until(qapp, lambda: window._connected and not window._busy)
    window.overview.mouse_view.buttonActivated.emit("side:5")
    assert window.stack.currentIndex() == 3
    assert window._nav_buttons[3].isChecked() is True
    assert window.macros_page.selected_button == "side:5"
    assert window.macros_page.button_table.currentRow() == 10
    assert window.overview.mouse_view._active == "side:5"


def test_action_button_morphs_into_spinner_and_check(qapp: QApplication, monkeypatch) -> None:
    from x39ctl.gui.widgets import ActionButton

    monkeypatch.delenv("X39CTL_REDUCED_MOTION", raising=False)
    button = ActionButton("Apply changes")
    button.resize(button.sizeHint())
    button.show()
    qapp.processEvents()
    full = button.width()
    assert full >= 100
    assert button.property("variant") == "primary"
    button.set_busy(True)
    assert button.state == "busy"
    assert button._width_anim is not None
    assert wait_until(qapp, lambda: button.width() <= button.height() + 2, timeout=3.0)
    assert button._spin_angle >= 0.0
    button.flash_success("Applied")
    assert button.text() == "\u2713 Applied"
    assert button.state == "success"
    assert button._hold_timer.isActive()
    # The animation itself is time-based, so wait for it instead of sleeping a fixed amount.
    assert wait_until(qapp, lambda: button.state == "idle", timeout=8.0)
    assert button.text() == "Apply changes"
    assert button.width() >= full
    assert button.width() == button.sizeHint().width()
    assert button._check_progress == 0.0
    button.close()


def test_action_button_reduced_motion_snaps(qapp: QApplication, monkeypatch) -> None:
    from PySide6.QtTest import QTest

    from x39ctl.gui.widgets import ActionButton

    monkeypatch.setenv("X39CTL_REDUCED_MOTION", "1")
    button = ActionButton("Apply")
    button.resize(button.sizeHint())
    button.show()
    qapp.processEvents()
    full = button.width()
    button.flash_success("Applied")
    assert button.state == "success"
    assert button._check_progress == 1.0
    assert button.width() == button.height()
    QTest.qWait(1050)
    assert button.state == "idle"
    assert button.text() == "Apply"
    assert button.width() >= full
    assert button.width() == button.sizeHint().width()
    button.close()


def test_sidebar_rail_slides_pill_and_respects_reduced_motion(
    make_window, monkeypatch, qapp: QApplication
) -> None:
    from PySide6.QtTest import QTest

    from x39ctl.gui.sidebar import EXPANDED_WIDTH, RAIL_WIDTH

    window, _service, _transport = make_window(auto_refresh=False)
    monkeypatch.delenv("X39CTL_REDUCED_MOTION", raising=False)
    window.show()
    qapp.processEvents()
    sidebar = window.sidebar
    assert sidebar.is_rail is False
    assert sidebar.width() == EXPANDED_WIDTH
    sidebar._nav_buttons[0].setChecked(True)
    sidebar.set_active(0, animate=False)
    start = sidebar.pill_rect()
    assert not start.isNull()

    window._nav_buttons[3].click()
    assert window.stack.currentIndex() == 3
    QTest.qWait(40)
    mid = sidebar.pill_rect()
    target = sidebar._target_for(3)
    assert not target.isNull()
    assert abs(mid.y() - target.y()) > 1.0
    QTest.qWait(520)
    assert abs(sidebar.pill_rect().y() - target.y()) < 0.75
    assert abs(sidebar.pill_rect().width() - target.width()) < 0.75

    sidebar.toggle_button.click()
    assert sidebar.is_rail is True
    assert sidebar.toggle_button.angle < 180.0
    QTest.qWait(620)
    assert sidebar.width() == RAIL_WIDTH
    assert abs(sidebar.toggle_button.angle - 180.0) < 0.01
    assert sidebar._nav_buttons[0]._label_alpha == 0.0
    assert sidebar.version_chip.isVisible() is False
    assert sidebar.status_pill.text.isVisible() is False
    assert sidebar.toggle_button.toolTip() == "Развернуть панель"

    monkeypatch.setenv("X39CTL_REDUCED_MOTION", "1")
    sidebar.toggle_rail()
    assert sidebar.is_rail is False
    assert sidebar.width() == EXPANDED_WIDTH
    assert sidebar.toggle_button.angle == 0.0
    assert sidebar.status_pill.text.isVisible() is True
    window.close()


def test_lighting_effect_picker_slides_highlight(make_window, monkeypatch, qapp: QApplication) -> None:
    from PySide6.QtTest import QTest

    window, _service, _transport = make_window()
    monkeypatch.delenv("X39CTL_REDUCED_MOTION", raising=False)
    window.show()
    assert wait_until(qapp, lambda: window._connected and not window._busy)
    window.navigate(2)
    qapp.processEvents()
    page = window.lighting_page
    grid = page._effect_grid
    assert page._effect_buttons[0].isChecked()
    grid.sync(animate=False)
    start = grid.pill_rect()
    assert not start.isNull()

    page._effect_buttons[2].click()
    assert page._mode_key == 2
    QTest.qWait(40)
    mid = grid.pill_rect()
    assert mid.x() > start.x() + 1.0
    QTest.qWait(380)
    final = grid.pill_rect()
    target = page._effect_buttons[2]
    assert abs(final.x() - target.x()) < 1.0
    assert abs(final.width() - target.width()) < 1.0

    monkeypatch.setenv("X39CTL_REDUCED_MOTION", "1")
    page._effect_buttons[4].click()
    snapped = grid.pill_rect()
    target = page._effect_buttons[4]
    assert abs(snapped.x() - target.x()) < 1.0
    window.close()


def test_macros_profile_dropdown_selects_with_keyboard(make_window, qapp: QApplication) -> None:
    from PySide6.QtTest import QTest

    from x39ctl.gui.dropdown import PopupDropdown

    window, _service, _transport = make_window()
    window.show()
    qapp.processEvents()
    assert wait_until(qapp, lambda: window._connected and not window._busy)
    page = window.macros_page
    combo = page.profile_combo
    assert isinstance(combo, PopupDropdown)
    assert combo.isEnabled()
    assert [combo.itemText(i) for i in range(combo.count())] == [
        f"Профиль {i + 1}" + (" (активен)" if i == 0 else "") for i in range(5)
    ]

    def press(widget, key: Qt.Key) -> None:
        # The offscreen platform never activates the window, so the popup cannot
        # grab the keyboard; deliver the key to the focused-role widget directly.
        QApplication.sendEvent(widget, QKeyEvent(QEvent.Type.KeyPress, key, Qt.KeyboardModifier.NoModifier))

    combo.showPopup()
    assert combo.isPopupOpen()
    QTest.qWait(450)
    press(combo._popup, Qt.Key.Key_Down)
    assert combo._highlighted == 1
    QTest.qWait(240)
    press(combo._popup, Qt.Key.Key_Return)
    assert combo.isPopupOpen() is False
    assert combo.currentIndex() == 1
    assert page._loaded_profile == 1
    window.close()


def test_side_view_opens_side_button_binding(make_window, qapp: QApplication) -> None:
    window, _service, _fake = make_window()
    assert wait_until(qapp, lambda: window.sensor_page._values != [])
    window.navigate(3)
    view = window.macros_page.device_view
    view.view_buttons["side"].click()
    assert wait_until(qapp, lambda: view.canvas._progress == 1.0)
    for number in range(1, 13):
        point = view.canvas.spot_rect(f"side:{number}").center().toPoint()
        QTest.mouseClick(view.canvas, Qt.MouseButton.LeftButton, pos=point)
        assert window.macros_page.selected_button == f"side:{number}"


def test_sensor_page_edits_and_applies_dpi(make_window, qapp: QApplication) -> None:
    window, _service, _fake = make_window()
    page = window.sensor_page
    assert wait_until(qapp, lambda: page._values != [])
    page.stage_buttons[1].click()
    page.spin.setValue(1250)
    assert page.apply_button.isEnabled()
    page.apply()
    assert wait_until(qapp, lambda: not _service.is_busy and not page.dirty)
    assert page._loaded[1][:2] == (1250, 1250)
    assert page._loaded_active == 2
