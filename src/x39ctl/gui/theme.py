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
BG = "#0D0F13"
SURFACE = "#14171D"
SIDEBAR = "#12151B"
CARD = "#171A21"
CARD_HOVER = "#1E222B"
CARD_ACTIVE = "#232934"
BORDER = "#2A2F3A"
BORDER_SOFT = "#20242D"
TEXT = "#F2F4F7"
MUTED = "#A3AAB8"
DIM = "#808999"
ACCENT = "#27D3A8"
ACCENT_HOVER = "#48E0BB"
ACCENT_PRESSED = "#1DB08C"
CYAN = "#7DB4FF"
GREEN = "#7EE8C0"
YELLOW = "#FFB26B"
RED = "#FF7D8C"
PURPLE = "#9CEBD6"
ON_ACCENT = "#06231C"
#: Neutral swatch used for unavailable profiles on the Lighting page.
EMPTY_RGB: tuple[int, int, int] = (142, 139, 134)

#: Component tokens (kept out of layout code and the stylesheet template).
INPUT_BG = "#11141A"
BTN_BG = "#171A21"
BTN_HOVER = "#232934"
BTN_PRESSED = "#11141A"
BTN_TEXT = "#E8E4DC"
DISABLED_BG = "#12131A"
DISABLED_BTN_BG = "#2A2B38"
DISABLED_TEXT = "#6C6A73"
TAG_BG = "#143A32"
TAG_TEXT = "#7FE9CF"
BADGE_BG = "#22232F"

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
    border-radius: 12px;
}

QFrame[card="hero"] {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #1A1E26, stop:0.55 ${CARD}, stop:1 #14171D);
    border: 1px solid #2A2F3A;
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
    border-color: #3A4150;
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
    border-radius: 10px;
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
    color: #07170F;
}

QPushButton[variant="primary"]:disabled {
    background: ${DISABLED_BTN_BG};
    border-color: ${DISABLED_BTN_BG};
    color: #8A8894;
}

QPushButton[variant="ghost"] {
    background: transparent;
    border-color: transparent;
    color: ${MUTED};
}

QPushButton[variant="ghost"]:hover {
    background: #1E222B;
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
    border: 1px solid #5B2C37;
    color: ${RED};
}

QPushButton[variant="danger"]:hover {
    background: #2A1A20;
    border-color: #7A3A46;
}

QPushButton[variant="danger"]:focus {
    border: 2px solid ${RED};
    padding: 8px 17px;
}

QPushButton[variant="danger"]:disabled {
    background: transparent;
    border-color: ${BORDER_SOFT};
    color: #6E5A60;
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
    background: #181922;
    color: ${TEXT};
}

QPushButton[nav="true"]:focus {
    border: 1px solid ${ACCENT};
    border-left: 3px solid ${ACCENT};
}

QPushButton[nav="true"]:checked {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #153A32, stop:1 #1A1E26);
    border: 1px solid #1F5A4B;
    border-left: 3px solid ${ACCENT};
    color: ${TEXT};
    font-weight: 700;
}

QPushButton[level="true"] {
    padding: 16px 2px;
    border-radius: 10px;
    color: ${MUTED};
}

QPushButton[level="true"]:checked {
    background: ${ACCENT};
    border-color: ${ACCENT};
    color: ${ON_ACCENT};
}

QSlider#DpiSlider {
    background: transparent;
    border: none;
    min-height: 26px;
}

QSlider#DpiSlider::groove:horizontal {
    border: none;
    height: 8px;
    border-radius: 4px;
    background: ${BORDER};
}

QSlider#DpiSlider::add-page:horizontal {
    border-radius: 4px;
    background: ${BORDER};
}

QSlider#DpiSlider::sub-page:horizontal {
    border-radius: 4px;
    background: ${ACCENT};
}

QSlider#DpiSlider::handle:horizontal {
    width: 20px;
    margin: -6px 0;
    border-radius: 10px;
    background: ${ACCENT};
}

QPushButton[chip="true"] {
    background: #171A21;
    border: 1px solid ${BORDER};
    border-radius: 14px;
    padding: 6px 13px;
    color: ${MUTED};
    font-size: 12px;
    font-weight: 650;
}

QPushButton[chip="true"]:hover {
    background: #232934;
    color: ${TEXT};
}

QPushButton[chip="true"]:focus {
    border: 2px solid ${ACCENT};
}

QPushButton[chip="true"][onboard="true"] {
    border-color: #236455;
}

QPushButton[chip="true"]:checked {
    background: #16463B;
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
    border-color: #3A4150;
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
    color: #6A6873;
    background: #0B0C12;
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
    border-color: #16463B;
}

QSlider::handle:horizontal:disabled {
    background: #55545F;
    border-color: #3A3946;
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
    background: #333442;
    min-height: 32px;
    border-radius: 4px;
}

QScrollBar::handle:vertical:hover {
    background: #4A4B5C;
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
    background: #333442;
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
    alternate-background-color: #14171D;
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
    background: #2B1A20;
    border-color: #5B2C37;
}

QFrame[banner="true"][kind="success"] {
    background: #14261F;
    border-color: #2B5A4A;
}

QFrame[banner="true"][kind="info"] {
    background: #1B1C28;
    border-color: #393A4F;
}

QFrame[banner="true"][kind="warning"] {
    background: #2C2316;
    border-color: #5E4A28;
}

QFrame[status-pill="true"] {
    background: #171A21;
    border: 1px solid ${BORDER};
    border-radius: 11px;
}

QFrame[status-pill="true"][online="true"] {
    background: #14261F;
    border-color: #2B5A4A;
}

QFrame[status-pill="true"][online="false"] {
    background: #2B1A20;
    border-color: #5B2C37;
}

QFrame#StatusBar {
    background: transparent;
    border-top: 1px solid ${BORDER_SOFT};
}

QProgressBar {
    background: #1E1F2B;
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
    background: #2C2545;
    color: ${PURPLE};
    border-radius: 6px;
    padding: 2px 8px;
    font-size: 10px;
    font-weight: 800;
}

QLabel[role="tag-warn"] {
    background: #2C2316;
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
    border-color: #393A4F;
    color: ${TAG_TEXT};
}

QLabel[role="status-tag"][kind="success"] {
    background: #14261F;
    border-color: #2B5A4A;
    color: ${GREEN};
}

QLabel[role="status-tag"][kind="warning"] {
    background: #2C2316;
    border-color: #5E4A28;
    color: ${YELLOW};
}

QLabel[role="status-tag"][kind="danger"] {
    background: #2B1A20;
    border-color: #5B2C37;
    color: ${RED};
}

QPushButton[effect="true"] {
    background: #0E0F15;
    border: 1px solid ${BORDER_SOFT};
    border-radius: 12px;
    padding: 10px 4px;
    color: ${MUTED};
    font-weight: 600;
    font-size: 12px;
}

QPushButton[effect="true"]:hover {
    background: #1D1E29;
    border-color: #3A4150;
    color: ${TEXT};
}

QPushButton[effect="true"][picker="true"] {
    background: transparent;
    border: 1px solid transparent;
    border-radius: 11px;
    padding: 10px 4px;
    color: ${MUTED};
}

QPushButton[effect="true"][picker="true"]:hover {
    background: rgba(255, 255, 255, 10);
    border-color: transparent;
    color: ${TEXT};
}

QPushButton[effect="true"][picker="true"]:checked {
    background: transparent;
    border: 1px solid transparent;
    color: ${TEXT};
    font-weight: 700;
}

QPushButton[effect="true"][picker="true"]:disabled {
    background: transparent;
    border-color: transparent;
    color: #5E5C66;
}

QPushButton[effect="true"][picker="true"]:focus,
QPushButton[effect="true"][picker="true"]:checked:focus {
    border: 2px solid ${ACCENT};
}

QPushButton[effect="true"]:focus {
    border: 2px solid ${ACCENT};
}

QPushButton[effect="true"]:checked {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #2E2B4A, stop:1 #232238);
    border: 1px solid ${ACCENT};
    color: ${TEXT};
    font-weight: 700;
}

QPushButton[effect="true"]:disabled {
    background: #0D0E14;
    border-color: ${BORDER_SOFT};
    color: #5E5C66;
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
    border-color: #333442;
    background: #0B0C12;
}

QRadioButton::indicator:checked:disabled {
    border-color: #45425C;
    background: #8A86A6;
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
    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text, QColor("#6A6873"))
    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText, QColor("#6A6873"))
    return palette


def apply_theme(app: QApplication) -> None:
    """Apply the font, palette and stylesheet to *app*."""
    app.setStyle("Fusion")
    app.setFont(preferred_font())
    app.setPalette(dark_palette())
    app.setStyleSheet(stylesheet())
