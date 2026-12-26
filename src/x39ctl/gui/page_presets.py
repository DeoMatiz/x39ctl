"""Presets and backups page."""

from __future__ import annotations

import contextlib
import re
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QMessageBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..backup import BackupStore, default_backup_dir
from ..device import Mouse
from ..preset import apply as apply_preset
from ..preset import load as load_preset
from ..preset import save as save_preset
from ..preset import snapshot as snapshot_preset
from .service import DeviceService, DeviceState, read_state
from .widgets import Card, PageHeader, make_button, make_label

_DPI_NAME = re.compile(r"^dpi_p([0-4])_.*\.bin$")


def _kind(path: Path) -> str:
    if _DPI_NAME.match(path.name):
        return "Блок DPI"
    if path.name.startswith("led_"):
        return "Записи LED"
    return "Полный пресет"


def _mtime(path: Path) -> float:
    """Sort key that tolerates a file disappearing between listing and stat."""
    try:
        return path.stat().st_mtime
    except OSError:
        return 0.0


def _human_size(size: int) -> str:
    if size < 1024:
        return f"{size} Б"
    if size < 1024 * 1024:
        return f"{size / 1024:.1f} КБ"
    return f"{size / (1024 * 1024):.1f} МБ"


class PresetsPage(QWidget):
    """Save full snapshots, browse automatic backups and restore them."""

    message = Signal(str, str)

    def __init__(
        self,
        service: DeviceService,
        backup_dir: Path | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.service = service
        self._backup_dir = Path(backup_dir) if backup_dir is not None else default_backup_dir()
        self._connected = False
        self._busy = False
        self._paths: list[Path] = []

        outer = QVBoxLayout(self)
        outer.setContentsMargins(28, 24, 28, 24)
        outer.setSpacing(16)

        header = PageHeader(
            "Пресеты и резервные копии",
            "Пресет хранит DPI и подсветку всех пяти профилей. Каждая запись также оставляет автоматическую резервную копию.",
        )
        self.folder_button = make_button("Открыть папку", variant="ghost", tooltip=str(self._backup_dir))
        self.save_button = make_button(
            "Сохранить пресет…", variant="primary", tooltip="Снять все профили в JSON-файл"
        )
        self.folder_button.clicked.connect(self.open_folder)
        self.save_button.clicked.connect(self.save_to_file)
        header.add_action(self.folder_button)
        header.add_action(self.save_button)
        outer.addWidget(header)

        create_card = Card(soft=True)
        create_layout = QHBoxLayout(create_card)
        create_layout.setContentsMargins(18, 13, 18, 13)
        create_layout.setSpacing(12)
        text = QVBoxLayout()
        text.setContentsMargins(0, 0, 0, 0)
        text.setSpacing(3)
        text.addWidget(make_label("Снять текущее состояние мыши", "h3"))
        text.addWidget(
            make_label(
                "Снимок включает активный профиль, все пять ступеней DPI и подсветку каждого профиля.",
                "dim",
                wrap=True,
            )
        )
        create_layout.addLayout(text, 1)
        self.quick_backup = make_button(
            "Сохранить в папку копий", tooltip="Записать пресет с меткой времени без диалога"
        )
        self.quick_backup.clicked.connect(self.backup_everything)
        create_layout.addWidget(self.quick_backup)
        outer.addWidget(create_card)

        list_card = Card()
        list_layout = QVBoxLayout(list_card)
        list_layout.setContentsMargins(20, 16, 20, 16)
        list_layout.setSpacing(10)

        list_header = QHBoxLayout()
        list_header.setContentsMargins(0, 0, 0, 0)
        list_header.addWidget(make_label("Папка резервных копий", "h3"))
        list_header.addSpacing(8)
        self.folder_label = make_label(str(self._backup_dir), "dim")
        self.folder_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        list_header.addWidget(self.folder_label, 1)
        self.refresh_button = make_button("Обновить список", variant="ghost")
        self.refresh_button.clicked.connect(self.reload)
        list_header.addWidget(self.refresh_button)
        list_layout.addLayout(list_header)

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["ФАЙЛ", "ТИП", "РАЗМЕР", "ИЗМЕНЁН"])
        self.table.verticalHeader().setVisible(False)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setShowGrid(False)
        self.table.setMinimumHeight(260)
        header_view = self.table.horizontalHeader()
        header_view.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for column in (1, 2, 3):
            header_view.setSectionResizeMode(column, QHeaderView.ResizeMode.ResizeToContents)
        self.table.itemSelectionChanged.connect(self._update_buttons)
        self.table.cellDoubleClicked.connect(lambda _row, _column: self._restore())
        list_layout.addWidget(self.table)

        self.empty_state = QFrame()
        self.empty_state.setProperty("card", "soft")
        empty_layout = QVBoxLayout(self.empty_state)
        empty_layout.setContentsMargins(18, 16, 18, 16)
        empty_layout.setSpacing(4)
        self.empty_title = make_label("Резервных копий пока нет", "h3")
        empty_layout.addWidget(self.empty_title)
        self.empty_label = make_label(
            "Используйте «Сохранить пресет», «Сохранить в папку копий» или любое действие «Применить» на других вкладках.",
            "dim",
            wrap=True,
        )
        empty_layout.addWidget(self.empty_label)
        list_layout.addWidget(self.empty_state)

        actions = QHBoxLayout()
        actions.setContentsMargins(0, 2, 0, 0)
        self.restore_button = make_button(
            "Восстановить выбранное", variant="danger", tooltip="Записать эту копию обратно в мышь"
        )
        self.restore_button.clicked.connect(self._restore)
        actions.addWidget(self.restore_button)
        actions.addStretch(1)
        actions.addWidget(make_label("Восстановление перезаписывает соответствующие профили.", "dim"))
        list_layout.addLayout(actions)
        outer.addWidget(list_card)
        outer.addStretch(1)

        self.reload()
        self._update_buttons()

    # -- backup list -------------------------------------------------------
    def reload(self) -> None:
        """Re-read the backup directory and refresh the table."""
        files: list[Path] = []
        try:
            for pattern in ("dpi_p*.bin", "led_*.json", "preset_*.json"):
                files.extend(path for path in self._backup_dir.glob(pattern) if path.is_file())
        except OSError:
            files = []
        unique = {path.resolve(): path for path in files}
        ordered = sorted(unique.values(), key=_mtime, reverse=True)
        self._paths = ordered
        self.table.setRowCount(len(ordered))
        for row, path in enumerate(ordered):
            try:
                stat = path.stat()
                modified = datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M:%S")
                size = _human_size(stat.st_size)
            except OSError:
                modified, size = "-", "-"
            values = (path.name, _kind(path), size, modified)
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                if column == 3:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.table.setItem(row, column, item)
        self.empty_state.setVisible(not ordered)
        self.empty_label.setVisible(not ordered)
        self.table.setVisible(bool(ordered))
        self._update_buttons()

    def _selected_path(self) -> Path | None:
        row = self.table.currentRow()
        if 0 <= row < len(self._paths):
            path: Path = self._paths[row]
            return path
        return None

    def _update_buttons(self) -> None:
        selected = self._selected_path() is not None
        self.restore_button.setEnabled(self._connected and selected and not self._busy)
        self.save_button.setEnabled(self._connected and not self._busy)
        self.quick_backup.setEnabled(self._connected and not self._busy)
        self.refresh_button.setEnabled(not self._busy)

    # -- state -------------------------------------------------------------
    def set_connected(self, connected: bool) -> None:
        self._connected = connected
        self._update_buttons()

    def set_busy(self, busy: bool) -> None:
        self._busy = busy
        self._update_buttons()

    # -- saving ------------------------------------------------------------
    def save_to_file(self) -> None:
        if not self._connected or self._busy:
            return
        default = str(Path.home() / "x39-pro-preset.json")
        filename, _filter = QFileDialog.getSaveFileName(
            self, "Сохранить пресет", default, "JSON-пресет (*.json)"
        )
        if not filename:
            return
        target = Path(filename)
        if target.suffix.lower() != ".json":
            target = target.with_suffix(".json")

        def work(mouse: Mouse) -> Path:
            preset = snapshot_preset(mouse)
            return save_preset(preset, target)

        self.service.run(work, self._on_saved, label="Сохранение пресета…")

    def backup_everything(self) -> None:
        """Capture all profiles into the backup folder (also used by Overview)."""
        if not self._connected or self._busy:
            return
        store = BackupStore(self._backup_dir)

        def work(mouse: Mouse) -> Path:
            return store.save_preset(snapshot_preset(mouse))

        self.service.run(work, self._on_saved, label="Резервное копирование всех профилей…")

    def _on_saved(self, result: object) -> None:
        self.reload()
        path = result if isinstance(result, Path) else None
        text = f"Пресет сохранён в {path.name}." if path is not None else "Пресет сохранён."
        self.message.emit("success", text)

    # -- restoring ---------------------------------------------------------
    def _restore(self) -> None:
        path = self._selected_path()
        if path is not None:
            self.restore_path(path)

    def restore_path(self, path: Path, *, confirm: bool = True) -> None:
        """Restore one backup file. Call with ``confirm=False`` from tests."""
        if not self._connected or self._busy or not path.is_file():
            return
        if confirm:
            answer = QMessageBox.question(
                self,
                "Восстановление копии",
                f"Восстановить эту копию и перезаписать соответствующие профили?\n\n{path.name}",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
        kind = _kind(path)

        def work(mouse: Mouse) -> DeviceState:
            match = _DPI_NAME.match(path.name)
            if kind == "Блок DPI" and match is not None:
                mouse.dpi.restore(path.read_bytes(), profile=int(match.group(1)))
            elif kind == "Записи LED":
                mouse.led.restore(path=path)
            else:
                apply_preset(mouse, load_preset(path))
            return read_state(mouse)

        self.service.run(work, self._on_restored, label=f"Восстановление {path.name}…")

    def _on_restored(self, result: object) -> None:
        self.reload()
        if isinstance(result, DeviceState):
            self.service.publish(result)
        self.message.emit("success", "Резервная копия восстановлена и проверена.")

    # -- misc --------------------------------------------------------------
    def open_folder(self) -> None:
        with contextlib.suppress(OSError):
            self._backup_dir.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self._backup_dir)))
