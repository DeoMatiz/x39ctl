"""Headless tests for the custom-painted PopupDropdown widget."""

from __future__ import annotations

import os
from collections.abc import Iterator

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("PySide6")

from PySide6.QtCore import QEvent, QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QSizePolicy, QWidget

from x39ctl.gui.dropdown import ITEM_HEIGHT, PANEL_PADDING, POPUP_MARGIN, PopupDropdown


@pytest.fixture(scope="session")
def qapp() -> QApplication:
    app = QApplication.instance()
    if not isinstance(app, QApplication):
        app = QApplication(["pytest"])
    return app


@pytest.fixture()
def reduced_motion(qapp: QApplication) -> Iterator[None]:
    previous = qapp.property("reducedMotion")
    qapp.setProperty("reducedMotion", True)
    try:
        yield
    finally:
        qapp.setProperty("reducedMotion", previous if previous is not None else False)


def make_dropdown(parent: QWidget | None = None) -> PopupDropdown:
    widget = PopupDropdown(parent)
    widget.addItem("Alpha", 1)
    widget.addItem("Beta", 2)
    widget.addItem("Gamma", 3)
    return widget


def test_api_semantics(qapp: QApplication) -> None:
    widget = PopupDropdown()
    events: list[int] = []
    widget.currentIndexChanged.connect(events.append)

    assert widget.count() == 0
    assert widget.itemCount == 0
    assert widget.currentIndex() == -1
    assert widget.currentData() is None
    assert widget.currentText() == ""
    assert widget.itemText(0) == ""
    assert not widget.isPopupOpen()

    widget.addItem("Alpha", 1)
    widget.addItem("Beta", 2)
    widget.addItem("Gamma", 3)
    assert widget.count() == 3
    assert widget.currentIndex() == 0
    assert widget.currentText() == "Alpha"
    assert widget.currentData() == 1
    assert events == []

    widget.setItemText(1, "Beta II")
    assert widget.itemText(1) == "Beta II"
    widget.setCurrentIndex(1)
    assert widget.currentText() == "Beta II"
    assert widget.currentData() == 2
    assert events == [1]

    widget.setCurrentIndex(1)
    assert events == [1]
    widget.setCurrentIndex(-1)
    widget.setCurrentIndex(99)
    assert widget.currentIndex() == 1
    assert events == [1]

    widget.setCurrentIndex(2)
    assert events == [1, 2]
    assert widget.currentText() == "Gamma"
    assert widget.currentData() == 3

    widget.setItemText(-1, "ignored")
    widget.setItemText(5, "ignored")
    assert widget.itemText(-1) == ""
    assert widget.itemText(5) == ""
    assert widget.itemText(2) == "Gamma"

    assert widget.height() == 36
    assert widget.sizePolicy().horizontalPolicy() == QSizePolicy.Policy.Expanding
    assert widget.sizePolicy().verticalPolicy() == QSizePolicy.Policy.Fixed
    assert widget.focusPolicy() == Qt.FocusPolicy.StrongFocus

    widget.setMinimumContentsLength(9)
    widget.setSizeAdjustPolicy("AdjustToMinimumContentsLengthWithIcon")
    widget.setEnabled(False)
    assert not widget.isEnabled()
    assert not widget.grab().isNull()
    widget.setEnabled(True)
    assert not widget.grab().isNull()

    empty = PopupDropdown()
    empty.showPopup()
    assert not empty.isPopupOpen()
    widget.deleteLater()
    empty.deleteLater()


def test_open_close_and_geometry(qapp: QApplication) -> None:
    widget = make_dropdown()
    widget.resize(220, 36)
    widget.move(60, 60)
    widget.show()
    QTest.qWait(10)
    assert not widget.isPopupOpen()

    widget.showPopup()
    assert widget.isPopupOpen()
    QTest.qWait(450)
    assert widget.isPopupOpen()
    assert widget._chevron_angle == pytest.approx(180.0, abs=0.01)

    field_origin = widget.mapToGlobal(QPoint(0, 0))
    panel_w = 220
    panel_h = 2 * PANEL_PADDING + 3 * ITEM_HEIGHT
    assert widget._popup.width() == panel_w + 2 * POPUP_MARGIN
    assert widget._popup.height() == panel_h + 2 * POPUP_MARGIN
    assert widget._popup.x() + POPUP_MARGIN == field_origin.x()
    assert widget._popup.y() + POPUP_MARGIN >= field_origin.y() + 36

    widget.hidePopup()
    assert not widget.isPopupOpen()
    assert not widget._popup.isVisible()
    QTest.qWait(240)
    assert widget._chevron_angle == pytest.approx(0.0, abs=0.05)
    widget.deleteLater()


def test_popup_flips_above_near_screen_bottom(qapp: QApplication) -> None:
    widget = make_dropdown()
    widget.resize(200, 36)
    widget.show()
    QTest.qWait(10)
    screen = widget.screen() or QApplication.primaryScreen()
    assert screen is not None
    available = screen.availableGeometry()
    widget.move(available.left() + 20, available.bottom() - 24)
    QTest.qWait(10)
    widget.showPopup()
    QTest.qWait(450)
    panel_h = 2 * PANEL_PADDING + 3 * ITEM_HEIGHT
    panel_top = widget._popup.y() + POPUP_MARGIN
    field_top = widget.mapToGlobal(QPoint(0, 0)).y()
    assert panel_top + panel_h <= field_top
    assert widget.isPopupOpen()
    widget.hidePopup()
    widget.deleteLater()


def test_keyboard_navigation_selects_and_emits(qapp: QApplication) -> None:
    widget = make_dropdown()
    widget.show()
    QTest.qWait(10)
    events: list[int] = []
    widget.currentIndexChanged.connect(events.append)

    QTest.keyClick(widget, Qt.Key.Key_Down)
    assert widget.isPopupOpen()
    QTest.qWait(450)
    QTest.keyClick(widget._popup, Qt.Key.Key_Down)
    QTest.keyClick(widget._popup, Qt.Key.Key_End)
    QTest.keyClick(widget._popup, Qt.Key.Key_Up)
    QTest.qWait(225)
    assert widget._highlighted == 1
    assert widget._highlight_pos == pytest.approx(1.0, abs=0.01)
    QTest.keyClick(widget._popup, Qt.Key.Key_Return)
    assert not widget.isPopupOpen()
    assert widget.currentIndex() == 1
    assert widget.currentData() == 2
    assert events == [1]
    widget.deleteLater()


def test_keyboard_triggers_home_and_space(qapp: QApplication, reduced_motion: None) -> None:
    widget = make_dropdown()
    widget.show()
    QTest.qWait(10)
    events: list[int] = []
    widget.currentIndexChanged.connect(events.append)

    QTest.keyClick(widget, Qt.Key.Key_Return)
    assert widget.isPopupOpen()
    QTest.keyClick(widget._popup, Qt.Key.Key_End)
    assert widget._highlighted == 2
    QTest.keyClick(widget._popup, Qt.Key.Key_Home)
    assert widget._highlighted == 0
    QTest.keyClick(widget._popup, Qt.Key.Key_Space)
    assert not widget.isPopupOpen()
    assert widget.currentIndex() == 0
    assert events == []

    QTest.keyClick(widget, Qt.Key.Key_Space)
    assert widget.isPopupOpen()
    widget.hidePopup()
    assert not widget.isPopupOpen()
    QTest.keyClick(widget, Qt.Key.Key_Space)
    assert widget.isPopupOpen()
    QTest.keyClick(widget._popup, Qt.Key.Key_End)
    QTest.keyClick(widget._popup, Qt.Key.Key_Return)
    assert not widget.isPopupOpen()
    assert widget.currentIndex() == 2
    assert events == [2]
    widget.deleteLater()


def test_escape_closes_without_change(qapp: QApplication) -> None:
    widget = make_dropdown()
    widget.show()
    QTest.qWait(10)
    events: list[int] = []
    widget.currentIndexChanged.connect(events.append)

    widget.showPopup()
    QTest.qWait(450)
    QTest.keyClick(widget._popup, Qt.Key.Key_Down)
    QTest.keyClick(widget._popup, Qt.Key.Key_Down)
    QTest.keyClick(widget._popup, Qt.Key.Key_Escape)
    assert not widget.isPopupOpen()
    assert widget.currentIndex() == 0
    assert events == []
    QTest.qWait(240)
    assert widget._chevron_angle == pytest.approx(0.0, abs=0.05)
    widget.deleteLater()


def test_mouse_click_and_hover_slide(qapp: QApplication) -> None:
    widget = make_dropdown()
    widget.show()
    QTest.qWait(10)
    events: list[int] = []
    widget.currentIndexChanged.connect(events.append)

    QTest.mouseClick(widget, Qt.MouseButton.LeftButton, pos=QPoint(20, 18))
    assert widget.isPopupOpen()
    QTest.qWait(450)
    assert widget._highlight_pos == pytest.approx(0.0, abs=0.01)

    popup = widget._popup
    QTest.mouseMove(popup, popup.item_center(2))
    QTest.qWait(30)
    assert widget._highlighted == 2
    assert 0.0 < widget._highlight_pos < 2.0
    QTest.qWait(200)
    assert widget._highlight_pos == pytest.approx(2.0, abs=0.01)
    assert not popup.grab().isNull()

    QTest.mouseClick(popup, Qt.MouseButton.LeftButton, pos=popup.item_center(2))
    assert not widget.isPopupOpen()
    assert widget.currentIndex() == 2
    assert widget.currentText() == "Gamma"
    assert events == [2]
    widget.deleteLater()


def test_click_outside_closes(qapp: QApplication) -> None:
    widget = make_dropdown()
    widget.show()
    QTest.qWait(10)

    widget.showPopup()
    QTest.qWait(450)
    QTest.mouseClick(widget._popup, Qt.MouseButton.LeftButton, pos=QPoint(2, 2))
    assert not widget.isPopupOpen()
    assert not widget._popup.isVisible()
    QTest.qWait(240)
    assert widget._chevron_angle == pytest.approx(0.0, abs=0.05)
    widget.deleteLater()


def test_deactivate_and_close_reset_state(qapp: QApplication, reduced_motion: None) -> None:
    widget = make_dropdown()
    widget.show()
    QTest.qWait(10)

    widget.showPopup()
    assert widget.isPopupOpen()
    QApplication.sendEvent(widget._popup, QEvent(QEvent.Type.WindowDeactivate))
    assert not widget.isPopupOpen()
    assert widget._chevron_angle == pytest.approx(0.0)
    assert not widget._popup.isVisible()

    widget.showPopup()
    assert widget.isPopupOpen()
    widget._popup.close()
    assert not widget.isPopupOpen()
    assert widget._chevron_angle == pytest.approx(0.0)
    widget.deleteLater()


def test_reduced_motion(qapp: QApplication, reduced_motion: None) -> None:
    widget = make_dropdown()
    widget.show()
    QTest.qWait(10)
    events: list[int] = []
    widget.currentIndexChanged.connect(events.append)

    QTest.keyClick(widget, Qt.Key.Key_Down)
    assert widget.isPopupOpen()
    assert widget._open_progress == pytest.approx(1.0)
    assert widget._chevron_angle == pytest.approx(180.0)
    assert widget._open_anim.state() != widget._open_anim.State.Running

    QTest.keyClick(widget._popup, Qt.Key.Key_Down)
    assert widget._highlighted == 1
    assert widget._highlight_pos == pytest.approx(1.0)
    assert widget._highlight_anim.state() != widget._highlight_anim.State.Running
    assert not widget._popup.grab().isNull()

    QTest.keyClick(widget._popup, Qt.Key.Key_Return)
    assert not widget.isPopupOpen()
    assert widget.currentIndex() == 1
    assert events == [1]
    assert widget._chevron_angle == pytest.approx(0.0)
    assert not widget.grab().isNull()
    widget.deleteLater()


def test_grab_smoke_during_open_animation(qapp: QApplication) -> None:
    widget = make_dropdown()
    widget.show()
    QTest.qWait(10)
    assert not widget.grab().isNull()

    widget.showPopup()
    QTest.qWait(30)
    assert not widget._popup.grab().isNull()
    assert 0.0 < widget._open_progress < 1.3
    QTest.qWait(160)
    assert not widget._popup.grab().isNull()
    QTest.qWait(290)
    assert widget._open_progress == pytest.approx(1.0, abs=0.01)
    assert not widget._popup.grab().isNull()
    widget.hidePopup()
    widget.deleteLater()
