"""File Organizer page: scan -> preview -> confirm -> move (in the background) -> undo."""

from __future__ import annotations

from PySide6.QtCore import Qt, Slot
from PySide6.QtWidgets import (
    QCheckBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QVBoxLayout,
)

from ..services.file_service import PathSafetyError, human_size, undo_batch, validate_directory
from ..services.organizer_service import CATEGORIES, ProposedMove, scan_folder
from ..workers.file_worker import QtJob, organize_job
from . import icons
from . import widgets as W
from .base_page import BasePage


class OrganizerPage(BasePage):
    key = "organizer"
    title = "File Organizer"
    subtitle = "Sort and organize your files into folders by type. Nothing moves until you confirm."
    illustration = "folder"

    def __init__(self, ctx):
        super().__init__(ctx)
        self.moves: list[ProposedMove] = []
        self.last_batch: str | None = None
        self._job: QtJob | None = None
        self._loading = False

        cols = QHBoxLayout()
        cols.setSpacing(14)
        self.body.addLayout(cols)

        left = QVBoxLayout()
        left.setSpacing(14)
        cols.addLayout(left, 3)

        src = W.Card()
        src.add_title("Select Source Folder", "organizer")
        self.folder = W.FolderPicker("C:\\Users\\You\\Downloads")
        src.box.addWidget(self.folder)
        row = QHBoxLayout()
        self.recursive = QCheckBox("Include files in sub-folders")
        row.addWidget(self.recursive)
        row.addStretch()
        self.scan_btn = W.make_button("Scan Files", "primary", "search")
        self.scan_btn.clicked.connect(self.scan)
        row.addWidget(self.scan_btn)
        src.box.addLayout(row)
        left.addWidget(src)

        prev = W.Card()
        self.count_label = W.label("", muted=True)
        prev.add_title("Preview Changes", "list", self.count_label)
        self.table = W.make_table(["", "File Name", "Category", "Moves to"], stretch_col=3)
        self.table.setColumnWidth(0, 36)
        self.table.setColumnWidth(1, 190)
        self.table.setColumnWidth(2, 110)
        self.table.setMinimumHeight(260)
        self.table.itemChanged.connect(self._on_item_changed)
        prev.box.addWidget(self.table)
        self.empty = W.EmptyState("Choose a folder and press “Scan Files” to see what would be moved.")
        prev.box.addWidget(self.empty)
        left.addWidget(prev, 1)

        right = W.Card()
        right.add_title("File Categories & Destinations", "layers")
        right.box.addWidget(W.label("Tick the types to organise. Relative folders are created inside the destination base.", muted=True, wrap=True))
        grid = QGridLayout()
        grid.setVerticalSpacing(8)
        self.cat_checks: dict[str, QCheckBox] = {}
        self.cat_dest: dict[str, QLineEdit] = {}
        self.cat_count: dict[str, QLabel] = {}
        for r, cat in enumerate(CATEGORIES):
            ic = QLabel()
            ic.setPixmap(icons.pixmap(cat.icon, "#705D50", 18))
            chk = QCheckBox(cat.name)
            chk.setChecked(True)
            chk.setToolTip(", ".join(cat.extensions) or "Everything that is not listed in the other categories")
            dest = QLineEdit(cat.default_folder)
            dest.setMaximumWidth(150)
            cnt = W.label("", muted=True)
            self.cat_checks[cat.name], self.cat_dest[cat.name], self.cat_count[cat.name] = chk, dest, cnt
            grid.addWidget(ic, r, 0)
            grid.addWidget(chk, r, 1)
            grid.addWidget(dest, r, 2)
            grid.addWidget(cnt, r, 3)
        right.box.addLayout(grid)
        right.box.addWidget(W.label("Destination base folder (optional)"))
        self.base = W.FolderPicker("Same as the source folder")
        right.box.addWidget(self.base)
        right.box.addStretch()
        note = W.Card(name="successBox", with_shadow=False, margins=(12, 10, 12, 10))
        note.box.addWidget(W.label("Files are never overwritten or deleted. Name clashes get “(1)”, “(2)”… and every move can be undone.", wrap=True))
        right.box.addWidget(note)
        cols.addWidget(right, 2)

        self.progress = QProgressBar()
        self.progress.setVisible(False)
        self.body.addWidget(self.progress)
        self.result = W.label("", wrap=True)
        self.result.setVisible(False)
        self.body.addWidget(self.result)

        bar = QHBoxLayout()
        bar.addStretch()
        self.undo_btn = W.make_button("Undo last organize", None, "undo")
        self.undo_btn.setEnabled(False)
        self.undo_btn.clicked.connect(self.undo)
        self.cancel_btn = W.make_button("Cancel")
        self.cancel_btn.clicked.connect(self.cancel)
        self.go_btn = W.make_button("Organize Files", "primary", "check")
        self.go_btn.setEnabled(False)
        self.go_btn.clicked.connect(self.organize)
        for b in (self.undo_btn, self.cancel_btn, self.go_btn):
            bar.addWidget(b)
        self.body.addLayout(bar)
        self.body.addStretch()

    def refresh(self) -> None:
        if not self.folder.text():
            default = self.ctx.repos.settings.get("organizer_folder")
            if default:
                self.folder.setText(default)
        self.undo_btn.setEnabled(bool(self.last_batch))

    # -- scan ------------------------------------------------------------------
    def _selected_categories(self) -> set[str]:
        return {n for n, c in self.cat_checks.items() if c.isChecked()}

    def scan(self) -> None:
        try:
            validate_directory(self.folder.text())
            if self.base.text():
                validate_directory(self.base.text(), must_exist=False)
        except PathSafetyError as exc:
            W.show_error(self, "Cannot scan this folder", str(exc))
            return
        cats = self._selected_categories()
        if not cats:
            W.show_error(self, "No categories", "Tick at least one file category.")
            return
        dests = {n: e.text().strip() or n for n, e in self.cat_dest.items()}
        folder, base, rec = self.folder.text(), self.base.text() or None, self.recursive.isChecked()
        self.scan_btn.setEnabled(False)
        self.scan_btn.setText("Scanning…")
        self._job = QtJob(self.ctx.tasks, "scan", lambda t, p: scan_folder(folder, cats, dests, base, rec))
        self._job.finished.connect(self._scan_done)
        self._job.failed.connect(self._scan_failed)
        self._job.start()

    @Slot(object)
    def _scan_done(self, moves) -> None:
        self.scan_btn.setEnabled(True)
        self.scan_btn.setText("Scan Files")
        self.moves = moves
        self._fill_table()

    @Slot(str)
    def _scan_failed(self, message: str) -> None:
        self.scan_btn.setEnabled(True)
        self.scan_btn.setText("Scan Files")
        W.show_error(self, "Scan failed", message)

    def _fill_table(self) -> None:
        self._loading = True
        self.table.setRowCount(0)
        src = self.folder.text()
        for m in self.moves:
            r = self.table.rowCount()
            self.table.insertRow(r)
            chk = W.item("")
            chk.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled)
            chk.setCheckState(Qt.CheckState.Checked if m.include else Qt.CheckState.Unchecked)
            self.table.setItem(r, 0, chk)
            self.table.setItem(r, 1, W.item(m.source.name))
            self.table.setItem(r, 2, W.item(m.category))
            tail = "…/" + "/".join(m.destination.parent.parts[-2:])
            note = "  (renamed: name taken)" if m.renamed_to_avoid_overwrite else ""
            self.table.setItem(r, 3, W.item(tail + note, f"From: {m.source}\nTo: {m.destination}"))
        self._loading = False
        counts: dict[str, int] = {}
        for m in self.moves:
            counts[m.category] = counts.get(m.category, 0) + 1
        for n, lab in self.cat_count.items():
            lab.setText(f"{counts[n]} file(s)" if n in counts else "")
        self.empty.setVisible(not self.moves)
        self.empty.setText("Nothing to organise: no matching files, or they are already in place." if not self.moves else "")
        self.table.setVisible(bool(self.moves))
        total = sum(m.size for m in self.moves)
        self.count_label.setText(f"{len(self.moves)} file(s) · {human_size(total)}" if self.moves else "")
        self._update_go()
        _ = src

    def _on_item_changed(self, it) -> None:
        if self._loading or it.column() != 0:
            return
        self.moves[it.row()].include = it.checkState() == Qt.CheckState.Checked
        self._update_go()

    def _update_go(self) -> None:
        n = sum(1 for m in self.moves if m.include)
        self.go_btn.setEnabled(n > 0 and self._job_idle())
        self.go_btn.setText(f"Organize {n} File{'s' if n != 1 else ''}" if n else "Organize Files")

    def _job_idle(self) -> bool:
        return not (self._job and self._job.handle and self._job.handle.state in ("queued", "running") and self.progress.isVisible())

    # -- execute -----------------------------------------------------------------
    def organize(self) -> None:
        chosen = [m for m in self.moves if m.include]
        if not chosen:
            return
        sample = "\n".join(f"{m.source.name}  →  {m.destination.parent}" for m in chosen[:8])
        if not W.confirm(self, "Organize files?", f"{len(chosen)} file(s) will be moved. Nothing is overwritten or deleted, and you can undo this afterwards.",
                         sample + ("\n…" if len(chosen) > 8 else ""), "Organize"):
            return
        self.progress.setVisible(True)
        self.progress.setRange(0, len(chosen))
        self.progress.setValue(0)
        self.result.setVisible(False)
        self.go_btn.setEnabled(False)
        self._job = organize_job(self.ctx, self.moves)
        self._job.progress.connect(self._progress)
        self._job.finished.connect(self._done)
        self._job.cancelled.connect(self._done)
        self._job.failed.connect(self._failed)
        self._job.start()

    @Slot(int, int, str)
    def _progress(self, done: int, total: int, name: str) -> None:
        self.progress.setMaximum(max(total, 1))
        self.progress.setValue(done)

    @Slot(object)
    def _done(self, res) -> None:
        self.progress.setVisible(False)
        if res is None:
            return
        self.last_batch = res.batch_id if res.moved else self.last_batch
        status = "error" if res.failed else ("warning" if res.cancelled else "success")
        text = f"{res.moved} file(s) moved" + (", cancelled" if res.cancelled else "") + (f", {len(res.failed)} failed" if res.failed else "")
        detail = "\n".join(f"{p}: {m}" for p, m in res.failed[:30]) or None
        self.ctx.repos.activity.add("File Organizer", status, f"{text} from {self.folder.text()}", error=detail, source="manual")
        self.result.setText(("⚠ " if res.failed else "✓ ") + text + (("\n" + detail) if detail else ""))
        self.result.setVisible(True)
        self.undo_btn.setEnabled(bool(self.last_batch))
        self.moves = []
        self._fill_table()

    @Slot(str)
    def _failed(self, message: str) -> None:
        self.progress.setVisible(False)
        self.ctx.repos.activity.add("File Organizer", "error", "Organizing failed", error=message)
        W.show_error(self, "Organizing failed", message)
        self._update_go()

    def cancel(self) -> None:
        if self._job and self.progress.isVisible():
            self._job.cancel()
            return
        self.moves = []
        self._fill_table()
        self.result.setVisible(False)

    def undo(self) -> None:
        if not self.last_batch:
            return
        if not W.confirm(self, "Undo organize", "Move the files back to where they were?", ok_text="Undo"):
            return
        res = undo_batch(self.last_batch, self.ctx.repos.journal)
        msg = f"Restored {res.restored} file(s)" + (f", {len(res.failed)} could not be restored" if res.failed else "")
        self.ctx.repos.activity.add("Undo: File Organizer", "warning" if res.failed else "success", msg,
                                    error="\n".join(f"{p}: {m}" for p, m in res.failed) or None)
        self.result.setText(msg)
        self.result.setVisible(True)
        if not res.failed:
            self.last_batch = None
        self.undo_btn.setEnabled(bool(self.last_batch))
