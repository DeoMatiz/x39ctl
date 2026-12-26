"""Settings and about page: device details, dry-run option and links."""

from __future__ import annotations

import contextlib
from pathlib import Path

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QGridLayout,
    QHBoxLayout,
    QVBoxLayout,
    QWidget,
)

from .._version import __version__
from ..backup import default_backup_dir
from .service import DeviceState
from .widgets import Card, PageHeader, ToggleSwitch, make_button, make_label

_LINKS = (
    ("Репозиторий GitHub", "https://github.com/DeoMatiz/x39ctl"),
    ("Сообщить о проблеме", "https://github.com/DeoMatiz/x39ctl/issues"),
    ("Заметки о протоколе", "https://github.com/DeoMatiz/x39ctl/blob/main/docs/protocol.md"),
    ("Python API", "https://github.com/DeoMatiz/x39ctl/blob/main/docs/api.md"),
)

#: (keys, description) rows for the shortcuts card.
_SHORTCUTS = (
    ("Ctrl+R / F5", "Прочитать мышь заново"),
    ("Ctrl+1 \u2026 Ctrl+6", "Переключение между страницами"),
    ("Ctrl+S", "Сохранить и назначить макрос на странице «Кнопки»"),
    ("Enter", "Редактировать выбранный блок макроса"),
    ("Delete", "Удалить выбранный блок макроса"),
    ("Ctrl+\u2191 / Ctrl+\u2193", "Переместить выбранный блок макроса"),
    ("Double-click", "Редактировать блок макроса или восстановить копию"),
)


class AboutPage(QWidget):
    """Device information, dry-run switch and project links."""

    dryRunToggled = Signal(bool)

    def __init__(self, backup_dir: Path | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._backup_dir = Path(backup_dir) if backup_dir is not None else default_backup_dir()
        self._connected = False
        self._busy = False

        outer = QVBoxLayout(self)
        outer.setContentsMargins(28, 24, 28, 24)
        outer.setSpacing(16)

        header = PageHeader(
            "Настройки",
            "Сведения об устройстве, безопасность и ссылки. x39ctl — неофициальный общественный проект.",
        )
        outer.addWidget(header)

        device_card = Card()
        device_layout = QVBoxLayout(device_card)
        device_layout.setContentsMargins(20, 16, 20, 16)
        device_layout.setSpacing(10)
        device_layout.addWidget(make_label("Подключённое устройство", "h3"))
        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(8)
        grid.setColumnStretch(1, 1)
        self._fields: dict[str, object] = {}
        rows = (
            ("product", "Устройство"),
            ("ids", "VID / PID"),
            ("serial", "Серийный номер"),
            ("profile", "Активный профиль"),
            ("interface", "HID-интерфейс"),
        )
        for row, (key, caption) in enumerate(rows):
            grid.addWidget(make_label(caption.upper(), "eyebrow"), row, 0, Qt.AlignmentFlag.AlignTop)
            value = make_label("-", "muted", wrap=True)
            value.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            self._fields[key] = value
            grid.addWidget(value, row, 1)
        device_layout.addLayout(grid)
        outer.addWidget(device_card)

        options_card = Card()
        options_layout = QVBoxLayout(options_card)
        options_layout.setContentsMargins(20, 16, 20, 16)
        options_layout.setSpacing(10)
        options_layout.addWidget(make_label("Параметры", "h3"))

        toggle_row = QHBoxLayout()
        toggle_row.setContentsMargins(0, 2, 0, 4)
        toggle_row.setSpacing(16)
        toggle_text = QVBoxLayout()
        toggle_text.setContentsMargins(0, 0, 0, 0)
        toggle_text.setSpacing(3)
        toggle_text.addWidget(make_label("Режим dry-run", "h3"))
        toggle_text.addWidget(
            make_label(
                "Читать мышь и имитировать запись, ничего не отправляя на устройство.", "muted", wrap=True
            )
        )
        self.dry_run = ToggleSwitch()
        self.dry_run.setToolTip("Читать мышь, но ничего не записывать")
        self.dry_run.toggled.connect(self.dryRunToggled.emit)
        toggle_row.addLayout(toggle_text, 1)
        toggle_row.addWidget(self.dry_run, 0, Qt.AlignmentFlag.AlignVCenter)
        options_layout.addLayout(toggle_row)
        dry_hint = make_label(
            "Полезно для осмотра нового устройства или проверки пресета без изменений. "
            "Переключатель переподключает мышь и обновляет окно.",
            "dim",
            wrap=True,
        )
        options_layout.addWidget(dry_hint)

        folder_row = QHBoxLayout()
        folder_row.setContentsMargins(0, 4, 0, 0)
        folder_row.setSpacing(10)
        folder_row.addWidget(make_label("ПАПКА РЕЗЕРВНЫХ КОПИЙ", "eyebrow"))
        self.folder_value = make_label(str(self._backup_dir), "chip")
        self.folder_value.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.folder_value.setWordWrap(True)
        folder_row.addWidget(self.folder_value, 1)
        self.open_button = make_button("Открыть", variant="ghost")
        self.open_button.clicked.connect(self._open_folder)
        folder_row.addWidget(self.open_button)
        options_layout.addLayout(folder_row)
        outer.addWidget(options_card)

        shortcuts_card = Card()
        shortcuts_layout = QVBoxLayout(shortcuts_card)
        shortcuts_layout.setContentsMargins(20, 14, 20, 16)
        shortcuts_layout.setSpacing(10)
        shortcuts_layout.addWidget(make_label("Горячие клавиши", "h3"))
        shortcuts_grid = QGridLayout()
        shortcuts_grid.setContentsMargins(0, 0, 0, 0)
        shortcuts_grid.setHorizontalSpacing(14)
        shortcuts_grid.setVerticalSpacing(7)
        shortcuts_grid.setColumnStretch(1, 1)
        self.shortcut_rows: list[tuple[str, str]] = []
        for row, (keys, caption) in enumerate(_SHORTCUTS):
            key_label = make_label(keys, "chip")
            desc_label = make_label(caption, "muted", wrap=True)
            shortcuts_grid.addWidget(key_label, row, 0, Qt.AlignmentFlag.AlignLeft)
            shortcuts_grid.addWidget(desc_label, row, 1)
            self.shortcut_rows.append((keys, caption))
        shortcuts_layout.addLayout(shortcuts_grid)
        outer.addWidget(shortcuts_card)

        info_row = QHBoxLayout()
        info_row.setSpacing(14)

        software_card = Card()
        software_layout = QVBoxLayout(software_card)
        software_layout.setContentsMargins(20, 16, 20, 16)
        software_layout.setSpacing(8)
        software_layout.addWidget(make_label("Программа", "h3"))
        version_label = make_label(f"x39ctl {__version__}", "accent")
        version_label.setProperty("size", "stat-small")
        software_layout.addWidget(version_label)
        software_layout.addWidget(make_label("Лицензия MIT. Требуется Python 3.10 или новее.", "dim"))
        for caption, url in _LINKS:
            button = make_button(caption, variant="ghost")
            button.setProperty("link", True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda _checked=False, target=url: self._open(target))
            software_layout.addWidget(button, 0, Qt.AlignmentFlag.AlignLeft)
        software_layout.addStretch(1)
        info_row.addWidget(software_card, 1)

        safety_card = Card()
        safety_layout = QVBoxLayout(safety_card)
        safety_layout.setContentsMargins(20, 16, 20, 16)
        safety_layout.setSpacing(7)
        safety_layout.addWidget(make_label("Безопасность", "h3"))
        notes = (
            "Каждая запись проверяется обратным чтением значения.",
            "Перед изменением DPI и подсветки сохраняется резервная копия с меткой времени.",
            "Активная ступень DPI хранится как 0–4; x39ctl никогда не записывает значение 5.",
            "Одновременно использовать HID-интерфейс производителя может только одна программа. Сначала закройте официальную утилиту.",
            "Бинарники, драйверы и графика производителя не поставляются. Проект не связан с Redragon и E-YOOSO.",
        )
        for note in notes:
            row_layout = QHBoxLayout()
            row_layout.setContentsMargins(0, 0, 0, 0)
            row_layout.setSpacing(8)
            bullet = make_label("•", "muted")
            bullet.setFixedWidth(10)
            row_layout.addWidget(bullet, 0, Qt.AlignmentFlag.AlignTop)
            row_layout.addWidget(make_label(note, "muted", wrap=True), 1)
            safety_layout.addLayout(row_layout)
        safety_layout.addStretch(1)
        info_row.addWidget(safety_card, 1)
        outer.addLayout(info_row)
        outer.addStretch(1)

    # -- state -------------------------------------------------------------
    def apply_state(self, state: DeviceState) -> None:
        self._connected = True
        info = state.info
        raw_path = info.path
        path_text = raw_path.decode("utf-8", "replace") if isinstance(raw_path, bytes) else str(raw_path)
        values = {
            "product": info.product or "X-39 PRO",
            "ids": f"0x{info.vendor_id:04X} / 0x{info.product_id:04X}",
            "serial": info.serial or "не сообщается",
            "profile": f"{state.active_profile + 1} из 5",
            "interface": path_text,
        }
        for key, value in values.items():
            label = self._fields[key]
            label.setText(value)  # type: ignore[attr-defined]
            label.setToolTip(value)  # type: ignore[attr-defined]

    def set_connected(self, connected: bool) -> None:
        self._connected = connected
        if not connected:
            for key, label in self._fields.items():
                text = "-" if key != "product" else "Нет подключения"
                label.setText(text)  # type: ignore[attr-defined]
                label.setToolTip("")  # type: ignore[attr-defined]
        self._update_buttons()

    def set_busy(self, busy: bool) -> None:
        self._busy = busy
        self._update_buttons()

    def set_dry_run(self, dry_run: bool) -> None:
        blocked = self.dry_run.blockSignals(True)
        self.dry_run.setChecked(dry_run)
        self.dry_run.blockSignals(blocked)

    def _update_buttons(self) -> None:
        self.dry_run.setEnabled(not self._busy)
        self.open_button.setEnabled(not self._busy)

    def _open(self, url: str) -> None:
        QDesktopServices.openUrl(QUrl(url))

    def _open_folder(self) -> None:
        with contextlib.suppress(OSError):
            self._backup_dir.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self._backup_dir)))
