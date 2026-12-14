"""Backup Manager page."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QUrl, Slot
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QProgressBar

from ..services.backup_service import validate_backup_paths
from ..services.file_service import PathSafetyError, human_size
from ..workers.backup_worker import backup_job
from . import widgets as W
from .base_page import BasePage
from .format import full_time


class BackupPage(BasePage):
    key = "backup"
    title = "Backup Manager"
    subtitle = "Copy a folder to a safe place and verify every file. Originals are never changed or deleted."
    illustration = "folder"

    def __init__(self, ctx):
        super().__init__(ctx)
        self._job = None
        card = W.Card()
        card.add_title("Create a backup", "backup")
        card.box.addWidget(W.label("Source folder"))
        self.src = W.FolderPicker("Folder to back up")
        card.box.addWidget(self.src)
        card.box.addWidget(W.label("Backup destination"))
        self.dst = W.FolderPicker("Where the backup is stored (a new dated folder is created inside)")
        card.box.addWidget(self.dst)
        row = QHBoxLayout()
        self.verify = QCheckBox("Verify every copied file (size + SHA-256)")
        self.verify.setChecked(True)
        row.addWidget(self.verify)
        row.addStretch()
        self.cancel_btn = W.make_button("Cancel", None, "x")
        self.cancel_btn.setEnabled(False)
        self.cancel_btn.clicked.connect(self.cancel)
        self.go = W.make_button("Create Backup", "primary", "backup")
        self.go.clicked.connect(self.start)
        row.addWidget(self.cancel_btn)
        row.addWidget(self.go)
        card.box.addLayout(row)
        self.progress = QProgressBar()
        self.progress.setVisible(False)
        card.box.addWidget(self.progress)
        self.current = W.label("", muted=True)
        card.box.addWidget(self.current)
        self.result = W.label("", wrap=True)
        self.result.setVisible(False)
        card.box.addWidget(self.result)
        self.body.addWidget(card)

        hist = W.Card()
        open_btn = W.make_button("Open backup folder", "soft", "folder-open")
        open_btn.clicked.connect(self.open_selected)
        hist.add_title("Backup history", "history", open_btn)
        self.table = W.make_table(["Started", "Source", "Backup folder", "Status", "Files", "Size", "Verified"], stretch_col=2)
        self.table.setMinimumHeight(240)
        for c, w in ((0, 120), (1, 190), (3, 120), (4, 110), (5, 80), (6, 80)):
            self.table.setColumnWidth(c, w)
        self.table.itemDoubleClicked.connect(self.show_details)
        hist.box.addWidget(self.table)
        self.empty = W.EmptyState("No backups yet.")
        hist.box.addWidget(self.empty)
        hist.box.addWidget(W.label("Tip: double-click a row to see failure details.", muted=True))
        self.body.addWidget(hist)
        self.body.addStretch()
        self._records = []

    def refresh(self) -> None:
        if not self.dst.text():
            self.dst.setText(self.ctx.repos.settings.get("backup_destination"))
        self.verify.setChecked(self.ctx.repos.settings.get_bool("backup_verify"))
        self._records = self.ctx.repos.backups.list()
        self.table.setRowCount(len(self._records))
        for r, rec in enumerate(self._records):
            self.table.setItem(r, 0, W.item(rec.started_at.strftime("%b %d, %H:%M"), full_time(rec.started_at)))
            self.table.setItem(r, 1, W.item("…" + rec.source_path[-26:] if len(rec.source_path) > 27 else rec.source_path, rec.source_path))
            self.table.setItem(r, 2, W.item("…" + rec.destination_path[-34:] if len(rec.destination_path) > 35 else rec.destination_path, rec.destination_path))
            self.table.setCellWidget(r, 3, W.cell_widget(W.status_badge(rec.status)))
            self.table.setItem(r, 4, W.item(f"{rec.files_copied}/{rec.files_total}" + (f" ({rec.files_failed} failed)" if rec.files_failed else "")))
            self.table.setItem(r, 5, W.item(human_size(rec.bytes_copied)))
            self.table.setItem(r, 6, W.item("Yes" if rec.verified else "No"))
        self.table.setVisible(bool(self._records))
        self.empty.setVisible(not self._records)

    def on_data_changed(self, kind: str) -> None:
        if kind == "backups":
            self.refresh()

    def start(self) -> None:
        try:
            validate_backup_paths(self.src.text(), self.dst.text())
        except PathSafetyError as exc:
            W.show_error(self, "Cannot start the backup", str(exc))
            return
        self.go.setEnabled(False)
        self.cancel_btn.setEnabled(True)
        self.progress.setVisible(True)
        self.progress.setRange(0, 0)
        self.result.setVisible(False)
        self._job = backup_job(self.ctx, self.src.text(), self.dst.text(), self.verify.isChecked())
        self._job.progress.connect(self._progress)
        self._job.finished.connect(self._done)
        self._job.cancelled.connect(self._done)
        self._job.failed.connect(self._failed)
        self._job.start()

    @Slot(int, int, str)
    def _progress(self, done: int, total: int, name: str) -> None:
        self.progress.setRange(0, max(total, 1))
        self.progress.setValue(done)
        self.current.setText(f"{done}/{total}  {name}")

    def _finish_ui(self) -> None:
        self.go.setEnabled(True)
        self.cancel_btn.setEnabled(False)
        self.progress.setVisible(False)
        self.current.setText("")

    @Slot(object)
    def _done(self, res) -> None:
        self._finish_ui()
        if res is not None:
            icon = "✓ " if res.status == "success" else "⚠ "
            self.result.setText(f"{icon}Backup {res.status}: {res.summary}\n{res.destination}")
            self.result.setVisible(True)
        self.refresh()

    @Slot(str)
    def _failed(self, message: str) -> None:
        self._finish_ui()
        W.show_error(self, "Backup failed", message)
        self.refresh()

    def cancel(self) -> None:
        if self._job:
            self._job.cancel()
            self.cancel_btn.setEnabled(False)

    def _selected(self):
        row = self.table.currentRow()
        return self._records[row] if 0 <= row < len(self._records) else None

    def open_selected(self) -> None:
        rec = self._selected()
        if rec is None:
            W.show_info(self, "Backup history", "Select a backup in the list first.")
            return
        if Path(rec.destination_path).exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(rec.destination_path))
        else:
            W.show_error(self, "Backup history", "That backup folder no longer exists.")

    def show_details(self, *_a) -> None:
        rec = self._selected()
        if rec:
            W.show_info(self, "Backup details", f"{rec.status.capitalize()} · {rec.files_copied}/{rec.files_total} files",
                        rec.error or "No problems were recorded.")
