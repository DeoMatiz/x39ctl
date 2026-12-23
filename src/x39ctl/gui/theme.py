"""Visual theme for the PySide6 GUI.

The palette is intentionally small: one dark surface stack, one accent, and a
handful of semantic colours. All widgets share the same stylesheet so the
application looks consistent on Windows, Linux and macOS.
"""

from __future__ import annotations

from string import Template

from PySide6.QtGui import QColor, QFont, QFontDatabase, QPalette
from PySide6.QtWidgets import QApplication

# --------------------------------------------------------------------------- #
# Palette
# --------------------------------------------------------------------------- #
BG = "#080D19"
SURFACE = "#0C1424"
SIDEBAR = "#0A111F"
CARD = "#101B2F"
CARD_HOVER = "#142039"
CARD_ACTIVE = "#16264A"
BORDER = "#223252"
BORDER_SOFT = "#19263F"
TEXT = "#EEF4FF"
MUTED = "#93A5C6"
DIM = "#7E90B2"
ACCENT = "#5B8CFF"
ACCENT_HOVER = "#7BA2FF"
ACCENT_PRESSED = "#4169D8"
CYAN = "#2DD4BF"
GREEN = "#34D399"
YELLOW = "#FBBF24"
RED = "#F87171"
PURPLE = "#A78BFA"
ON_ACCENT = "#FFFFFF"
#: Neutral swatch used for unavailable profiles on the Lighting page.
EMPTY_RGB: tuple[int, int, int] = (100, 110, 130)

#: Component tokens (kept out of layout code and the stylesheet template).
INPUT_BG = "#0B1526"
BTN_BG = "#16213A"
BTN_HOVER = "#1B2946"
BTN_PRESSED = "#121C31"
BTN_TEXT = "#DCE6FA"
DISABLED_BG = "#0D1627"
DISABLED_BTN_BG = "#273A63"
DISABLED_TEXT = "#556482"
TAG_BG = "#172A4E"
TAG_TEXT = "#9CC0FF"
BADGE_BG = "#1A2740"

#: Colours used for the quick-pick row in the lighting editor.
PALETTE: tuple[str, ...] = (
    "#FF4D4D",
    "#FF8A3D",
    "#FFD166",
    "#7CFF6B",
    "#2DD4BF",
    "#01FFFF",
    "#4DA3FF",
    "#8B7CFF",
    "#FF6BD6",
    "#FFFFFF",
)

_TEMPLATE = Template(
    """
QWidget {
    color: ${TEXT};
    font-size: 14px;
}

QMainWindow, QWidget#Root {
    background: ${BG};
}

QWidget#Content {
    background: ${BG};
}

QFrame#Sidebar {
    background: ${SIDEBAR};
    border-right: 1px solid ${BORDER_SOFT};
}

QLabel {
    background: transparent;
}

QLabel[role="brand"] {
    font-size: 21px;
    font-weight: 800;
    color: ${TEXT};
}

QLabel[role="brand-sub"] {
    font-size: 10px;
    font-weight: 700;
    letter-spacing: 2px;
    color: ${DIM};
}

QLabel[role="h1"] {
    font-size: 27px;
    font-weight: 800;
    color: ${TEXT};
}

QLabel[role="h2"] {
    font-size: 19px;
    font-weight: 700;
    color: ${TEXT};
}

QLabel[role="h3"] {
    font-size: 15px;
    font-weight: 700;
    color: ${TEXT};
}

QLabel[role="muted"] {
    color: ${MUTED};
}

QLabel[role="dim"] {
    color: ${DIM};
    font-size: 12px;
}

QLabel[role="mono"] {
    font-family: "Cascadia Mono", "SF Mono", "DejaVu Sans Mono", monospace;
    font-size: 12px;
    color: ${MUTED};
}

QLabel[role="stat"] {
    font-size: 30px;
    font-weight: 800;
    color: ${TEXT};
}

QLabel[role="stat-small"] {
    font-size: 22px;
    font-weight: 750;
    color: ${TEXT};
}

QLabel[role="eyebrow"] {
    font-size: 10px;
    font-weight: 800;
    letter-spacing: 1.6px;
    color: ${DIM};
}

QLabel[role="overline"] {
    font-size: 10px;
    font-weight: 800;
    letter-spacing: 2px;
    color: ${ACCENT};
}

QLabel[role="link"] {
    color: ${ACCENT};
}

QLabel[role="success"] {
    color: ${GREEN};
}

QLabel[role="warning"] {
    color: ${YELLOW};
}

QLabel[role="danger"] {
    color: ${RED};
}

QFrame[card="true"] {
    background: ${CARD};
    border: 1px solid ${BORDER};
    border-radius: 18px;
}

QFrame[card="hero"] {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #14213A, stop:0.55 ${CARD}, stop:1 #0D1729);
    border: 1px solid #26395C;
    border-radius: 20px;
}

QFrame[card="soft"] {
    background: ${SURFACE};
    border: 1px solid ${BORDER_SOFT};
    border-radius: 14px;
}

QFrame[stage-row="true"] {
    background: ${SURFACE};
    border: 1px solid ${BORDER_SOFT};
    border-radius: 12px;
}

QFrame[stage-row="true"][active="true"] {
    background: ${CARD_ACTIVE};
    border: 1px solid ${ACCENT};
}

QFrame[separator="true"] {
    background: ${BORDER_SOFT};
    border: none;
    max-height: 1px;
    min-height: 1px;
}

QPushButton {
    background: ${BTN_BG};
    border: 1px solid ${BORDER};
    border-radius: 12px;
    padding: 9px 18px;
    color: ${BTN_TEXT};
    font-weight: 650;
}

QPushButton:hover {
    background: ${BTN_HOVER};
    border-color: #2D4066;
}

QPushButton:pressed {
    background: ${BTN_PRESSED};
}

QPushButton:focus {
    border: 2px solid ${ACCENT};
    padding: 8px 17px;
}

QPushButton:disabled {
    background: ${DISABLED_BG};
    border-color: ${BORDER_SOFT};
    color: ${DISABLED_TEXT};
}

QPushButton[variant="primary"] {
    background: ${ACCENT};
    border: 1px solid ${ACCENT_HOVER};
    border-radius: 18px;
    padding: 9px 22px;
    color: ${ON_ACCENT};
    font-weight: 700;
}

QPushButton[variant="primary"]:hover {
    background: ${ACCENT_HOVER};
}

QPushButton[variant="primary"]:focus {
    border: 2px solid ${ON_ACCENT};
    padding: 8px 21px;
}

QPushButton[variant="primary"]:pressed {
    background: ${ACCENT_PRESSED};
    padding-top: 10px;
    padding-bottom: 8px;
}

QPushButton[variant="primary"][state="success"] {
    background: ${GREEN};
    border-color: ${GREEN};
    color: #06231A;
}

QPushButton[variant="primary"]:disabled {
    background: ${DISABLED_BTN_BG};
    border-color: ${DISABLED_BTN_BG};
    color: #8C9DBC;
}

QPushButton[variant="ghost"] {
    background: transparent;
    border-color: transparent;
    color: ${MUTED};
}

QPushButton[variant="ghost"]:hover {
    background: #141F35;
    color: ${TEXT};
}

QPushButton[variant="ghost"]:focus {
    border: 2px solid ${ACCENT_HOVER};
    padding: 8px 17px;
}

QPushButton[variant="ghost"]:disabled {
    background: transparent;
    border-color: transparent;
    color: ${DISABLED_TEXT};
}

QPushButton[variant="danger"] {
    background: transparent;
    border: 1px solid #5A2A37;
    color: ${RED};
}

QPushButton[variant="danger"]:hover {
    background: #2A1720;
    border-color: #7E3446;
}

QPushButton[variant="danger"]:focus {
    border: 2px solid ${RED};
    padding: 8px 17px;
}

QPushButton[variant="danger"]:disabled {
    background: transparent;
    border-color: ${BORDER_SOFT};
    color: #6B4A56;
}

QPushButton[nav="true"] {
    background: transparent;
    border: 1px solid transparent;
    border-left: 3px solid transparent;
    border-radius: 12px;
    padding: 10px 14px 10px 11px;
    text-align: left;
    color: ${MUTED};
    font-weight: 600;
}

QPushButton[nav="true"]:hover {
    background: #111C31;
    color: ${TEXT};
}

QPushButton[nav="true"]:focus {
    border: 1px solid ${ACCENT};
    border-left: 3px solid ${ACCENT};
}

QPushButton[nav="true"]:checked {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #1B2F57, stop:1 #14213A);
    border: 1px solid #2A4275;
    border-left: 3px solid ${ACCENT};
    color: ${TEXT};
    font-weight: 700;
}

QPushButton[chip="true"] {
    background: #101B2F;
    border: 1px solid ${BORDER};
    border-radius: 14px;
    padding: 6px 13px;
    color: ${MUTED};
    font-size: 12px;
    font-weight: 650;
}

QPushButton[chip="true"]:hover {
    background: #16233D;
    color: ${TEXT};
}

QPushButton[chip="true"]:focus {
    border: 2px solid ${ACCENT};
}

QPushButton[chip="true"][onboard="true"] {
    border-color: #35528A;
}

QPushButton[chip="true"]:checked {
    background: #1C3157;
    border-color: ${ACCENT};
    color: ${TEXT};
}

QLineEdit, QSpinBox, QComboBox, QDoubleSpinBox, QPlainTextEdit {
    background: ${INPUT_BG};
    border: 1px solid ${BORDER};
    border-radius: 10px;
    padding: 7px 11px;
    selection-background-color: ${ACCENT};
    selection-color: ${ON_ACCENT};
    color: ${TEXT};
}

QLineEdit:hover, QSpinBox:hover, QComboBox:hover, QDoubleSpinBox:hover, QPlainTextEdit:hover {
    border-color: #2D4066;
}

QLineEdit:focus, QSpinBox:focus, QComboBox:focus, QDoubleSpinBox:focus {
    border: 2px solid ${ACCENT};
    padding: 6px 10px;
}

QPlainTextEdit {
    font-family: "Cascadia Mono", "SF Mono", "DejaVu Sans Mono", monospace;
    font-size: 12px;
    padding: 8px 10px;
}

QPlainTextEdit:focus {
    border: 2px solid ${ACCENT};
    padding: 7px 9px;
}

QLineEdit[invalid="true"] {
    border-color: ${RED};
}

QLineEdit:disabled, QSpinBox:disabled, QComboBox:disabled, QDoubleSpinBox:disabled,
QPlainTextEdit:disabled {
    color: #5B6A88;
    background: #0A1220;
    border-color: ${BORDER_SOFT};
}

QSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {
    width: 18px;
    background: transparent;
    border: none;
}

QComboBox::drop-down {
    width: 24px;
    border: none;
}

QComboBox QAbstractItemView {
    background: ${CARD};
    border: 1px solid ${BORDER};
    border-radius: 8px;
    padding: 4px;
    selection-background-color: ${CARD_ACTIVE};
    selection-color: ${TEXT};
    outline: none;
}

QCheckBox {
    color: ${MUTED};
    spacing: 7px;
    font-size: 12px;
}

QCheckBox::indicator {
    width: 16px;
    height: 16px;
    border-radius: 5px;
    border: 1px solid ${BORDER};
    background: ${INPUT_BG};
}

QCheckBox:focus {
    color: ${TEXT};
}

QCheckBox:focus::indicator {
    border-color: ${ACCENT};
}

QCheckBox::indicator:checked {
    background: ${ACCENT};
    border-color: ${ACCENT_HOVER};
}

QSlider::groove:horizontal {
    height: 8px;
    border-radius: 4px;
    background: ${BADGE_BG};
}

QSlider::sub-page:horizontal {
    height: 8px;
    border-radius: 4px;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 ${ACCENT}, stop:1 ${CYAN});
}

QSlider::handle:horizontal {
    width: 18px;
    height: 18px;
    margin: -5px 0;
    border-radius: 9px;
    background: ${ACCENT};
    border: 3px solid ${INPUT_BG};
}

QSlider:focus::handle {
    background: ${ACCENT_HOVER};
    border-color: ${ACCENT};
}

QSlider::handle:horizontal:hover {
    background: ${ACCENT_HOVER};
    border-color: #1C3157;
}

QSlider::handle:horizontal:disabled {
    background: #4C5B78;
    border-color: #33415F;
}

QScrollArea {
    border: none;
    background: transparent;
}

QScrollArea > QWidget > QWidget {
    background: transparent;
}

QScrollBar:vertical {
    background: transparent;
    width: 10px;
    margin: 2px 0;
}

QScrollBar::handle:vertical {
    background: #283A5C;
    min-height: 32px;
    border-radius: 4px;
}

QScrollBar::handle:vertical:hover {
    background: #394F79;
}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
    background: none;
    height: 0;
}

QScrollBar:horizontal {
    background: transparent;
    height: 10px;
    margin: 0 2px;
}

QScrollBar::handle:horizontal {
    background: #283A5C;
    min-width: 32px;
    border-radius: 4px;
}

QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal,
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {
    background: none;
    width: 0;
}

QListWidget {
    background: transparent;
    border: none;
    outline: none;
}

QTableWidget {
    background: ${SURFACE};
    alternate-background-color: #0D1729;
    border: 1px solid ${BORDER_SOFT};
    border-radius: 12px;
    gridline-color: ${BORDER_SOFT};
    selection-background-color: ${CARD_ACTIVE};
    selection-color: ${TEXT};
}

QTableWidget::item {
    padding: 7px 8px;
    border: none;
}

QHeaderView::section {
    background: ${INPUT_BG};
    color: ${DIM};
    border: none;
    border-bottom: 1px solid ${BORDER};
    padding: 8px;
    font-size: 11px;
    font-weight: 700;
}

QTableWidget[dense="true"] {
    font-size: 13px;
}

QTableWidget[dense="true"]::item {
    padding: 7px 5px;
}

QTableWidget[dense="true"] QHeaderView::section {
    padding: 8px 5px;
}

QTableCornerButton::section {
    background: ${INPUT_BG};
    border: none;
}

QToolTip {
    background: ${CARD};
    color: ${TEXT};
    border: 1px solid ${BORDER};
    border-radius: 10px;
    padding: 6px 8px;
}

QMessageBox, QFileDialog, QColorDialog, QDialog {
    background: ${SURFACE};
}

QFrame[banner="true"] {
    border-radius: 12px;
    border: 1px solid ${BORDER};
    background: ${CARD};
}

QFrame[banner="true"][kind="error"] {
    background: #26141B;
    border-color: #5A2A37;
}

QFrame[banner="true"][kind="success"] {
    background: #10231F;
    border-color: #225246;
}

QFrame[banner="true"][kind="info"] {
    background: #111E36;
    border-color: #28406A;
}

QFrame[banner="true"][kind="warning"] {
    background: #261F10;
    border-color: #5B4A1E;
}

QFrame[status-pill="true"] {
    background: #101B2F;
    border: 1px solid ${BORDER};
    border-radius: 11px;
}

QFrame[status-pill="true"][online="true"] {
    background: #10231F;
    border-color: #225246;
}

QFrame[status-pill="true"][online="false"] {
    background: #26141B;
    border-color: #5A2A37;
}

QFrame#StatusBar {
    background: transparent;
    border-top: 1px solid ${BORDER_SOFT};
}

QProgressBar {
    background: #131F35;
    border: none;
    border-radius: 2px;
    max-height: 4px;
    min-height: 4px;
}

QProgressBar::chunk {
    background: ${ACCENT};
    border-radius: 2px;
}

QLabel[role="accent"] {
    color: ${ACCENT};
}

QLabel[role="accent"][size="stat-small"] {
    font-size: 22px;
    font-weight: 750;
}

QLabel[role="tag"] {
    background: ${TAG_BG};
    color: ${TAG_TEXT};
    border-radius: 6px;
    padding: 2px 8px;
    font-size: 10px;
    font-weight: 800;
}

QLabel[role="tag-exp"] {
    background: #2A2145;
    color: ${PURPLE};
    border-radius: 6px;
    padding: 2px 8px;
    font-size: 10px;
    font-weight: 800;
}

QLabel[role="tag-warn"] {
    background: #2B2310;
    color: ${YELLOW};
    border-radius: 6px;
    padding: 2px 8px;
    font-size: 10px;
    font-weight: 800;
}

QLabel[role="badge"] {
    background: ${BADGE_BG};
    color: ${TEXT};
    border-radius: 15px;
    font-size: 13px;
    font-weight: 800;
}

QLabel[role="chip"] {
    background: ${INPUT_BG};
    border: 1px solid ${BORDER_SOFT};
    border-radius: 8px;
    padding: 4px 9px;
    font-family: "Cascadia Mono", "SF Mono", "DejaVu Sans Mono", monospace;
    font-size: 12px;
    font-weight: 600;
    color: ${TEXT};
}

QLabel[role="status-tag"] {
    background: ${INPUT_BG};
    border: 1px solid ${BORDER_SOFT};
    border-radius: 11px;
    padding: 3px 10px;
    font-size: 11px;
    font-weight: 700;
    color: ${MUTED};
}

QLabel[role="status-tag"][kind="accent"] {
    background: ${TAG_BG};
    border-color: #28406A;
    color: ${TAG_TEXT};
}

QLabel[role="status-tag"][kind="success"] {
    background: #10231F;
    border-color: #225246;
    color: ${GREEN};
}

QLabel[role="status-tag"][kind="warning"] {
    background: #2B2310;
    border-color: #5B4A1E;
    color: ${YELLOW};
}

QLabel[role="status-tag"][kind="danger"] {
    background: #26141B;
    border-color: #5A2A37;
    color: ${RED};
}

QPushButton[effect="true"] {
    background: #0E182B;
    border: 1px solid ${BORDER_SOFT};
    border-radius: 12px;
    padding: 10px 4px;
    color: ${MUTED};
    font-weight: 600;
    font-size: 12px;
}

QPushButton[effect="true"]:hover {
    background: #142139;
    border-color: #2D4066;
    color: ${TEXT};
}

QPushButton[effect="true"]:focus {
    border: 2px solid ${ACCENT};
}

QPushButton[effect="true"]:checked {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #1E3560, stop:1 #16264A);
    border: 1px solid ${ACCENT};
    color: ${TEXT};
    font-weight: 700;
}

QPushButton[effect="true"]:disabled {
    background: #0B1424;
    border-color: ${BORDER_SOFT};
    color: #4A5976;
}

QRadioButton {
    color: ${MUTED};
    spacing: 6px;
}

QRadioButton::indicator {
    width: 18px;
    height: 18px;
    border-radius: 10px;
    border: 2px solid ${BORDER};
    background: ${INPUT_BG};
}

QRadioButton:focus {
    color: ${TEXT};
}

QRadioButton:focus::indicator {
    border-color: ${ACCENT};
}

QRadioButton::indicator:hover {
    border-color: ${ACCENT};
}

QRadioButton::indicator:checked {
    border: 2px solid ${ACCENT};
    background: ${ACCENT};
}

QRadioButton::indicator:disabled {
    border-color: #2A3550;
    background: #0A1220;
}

QRadioButton::indicator:checked:disabled {
    border-color: #34466E;
    background: #6E7FA3;
}

QPushButton[link="true"] {
    background: transparent;
    border: none;
    padding: 0;
    color: ${ACCENT};
    font-weight: 600;
    text-align: left;
}

QPushButton[link="true"]:hover {
    color: ${ACCENT_HOVER};
}

QPushButton[link="true"]:focus {
    color: ${ACCENT_HOVER};
    text-decoration: underline;
}
"""
)


def stylesheet() -> str:
    """Render the stylesheet with the current palette."""
    return _TEMPLATE.substitute(globals())


def preferred_font() -> QFont:
    """Pick a good UI font for the current platform."""
    available = set(QFontDatabase.families())
    for family in (
        "Inter",
        "Segoe UI Variable Text",
        "Segoe UI",
        "SF Pro Text",
        "Noto Sans",
        "DejaVu Sans",
    ):
        if family in available:
            break
    else:
        family = QFontDatabase.systemFont(QFontDatabase.SystemFont.GeneralFont).family()
    font = QFont(family)
    font.setPointSizeF(10.0)
    return font


def dark_palette() -> QPalette:
    """A dark palette for native dialogs and unstyled controls."""
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor(SURFACE))
    palette.setColor(QPalette.ColorRole.WindowText, QColor(TEXT))
    palette.setColor(QPalette.ColorRole.Base, QColor(INPUT_BG))
    palette.setColor(QPalette.ColorRole.AlternateBase, QColor(CARD))
    palette.setColor(QPalette.ColorRole.ToolTipBase, QColor(CARD))
    palette.setColor(QPalette.ColorRole.ToolTipText, QColor(TEXT))
    palette.setColor(QPalette.ColorRole.Text, QColor(TEXT))
    palette.setColor(QPalette.ColorRole.Button, QColor(BTN_BG))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor(TEXT))
    palette.setColor(QPalette.ColorRole.BrightText, QColor(ON_ACCENT))
    palette.setColor(QPalette.ColorRole.Link, QColor(ACCENT))
    palette.setColor(QPalette.ColorRole.Highlight, QColor(ACCENT))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor(ON_ACCENT))
    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text, QColor("#5B6A88"))
    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText, QColor("#5B6A88"))
    return palette


def apply_theme(app: QApplication) -> None:
    """Apply the font, palette and stylesheet to *app*."""
    app.setStyle("Fusion")
    app.setFont(preferred_font())
    app.setPalette(dark_palette())
    app.setStyleSheet(stylesheet())
