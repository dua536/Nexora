"""Bulk Renamer page: options -> live before/after preview -> confirm -> rename -> undo."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Slot
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QLineEdit,
    QProgressBar,
    QSpinBox,
)

from ..services.file_service import PathSafetyError, list_files, undo_batch, validate_directory
from ..services.rename_service import RenameOptions, RenamePlan, build_preview
from ..workers.file_worker import QtJob, rename_job
from . import widgets as W
from .base_page import BasePage

MAX_FILES = 5000
BAD = {"duplicate": "Duplicate name", "exists": "Already exists", "invalid": "Invalid name"}


class RenamerPage(BasePage):
    key = "renamer"
    title = "Bulk Renamer"
    subtitle = "Rename many files at once with patterns. Review every change before applying."
    illustration = "docgear"

    def __init__(self, ctx):
        super().__init__(ctx)
        self.files: list[Path] = []
        self.plans: list[RenamePlan] = []
        self.last_batch: str | None = None
        self._job: QtJob | None = None
        self._loading = False

        cols = QHBoxLayout()
        cols.setSpacing(14)
        self.body.addLayout(cols)

        opts = W.Card()
        opts.add_title("Rename Options", "renamer")
        self.folder = W.FolderPicker("Folder containing the files")
        self.folder.changed.connect(lambda _t: None)
        opts.box.addWidget(self.folder)
        row = QHBoxLayout()
        self.ext_filter = QLineEdit()
        self.ext_filter.setPlaceholderText("Only these types, e.g. .jpg,.png (optional)")
        row.addWidget(self.ext_filter, 1)
        load = W.make_button("Load Files", "soft", "folder-open")
        load.clicked.connect(self.load_folder)
        pick = W.make_button("Choose Files…", "soft")
        pick.clicked.connect(self.choose_files)
        row.addWidget(load)
        row.addWidget(pick)
        opts.box.addLayout(row)

        g = QGridLayout()
        g.setVerticalSpacing(8)
        self.prefix, self.suffix = QLineEdit(), QLineEdit()
        self.find, self.replace = QLineEdit(), QLineEdit()
        self.prefix.setPlaceholderText("e.g. Project_")
        self.suffix.setPlaceholderText("e.g. _v1")
        self.find.setPlaceholderText("text to find")
        self.replace.setPlaceholderText("replace with")
        for r, (lab, w) in enumerate(
            [
                ("Prefix", self.prefix),
                ("Suffix", self.suffix),
                ("Find", self.find),
                ("Replace with", self.replace),
            ]
        ):
            g.addWidget(W.label(lab), r, 0)
            g.addWidget(w, r, 1)
        self.case = QCheckBox("Match case when finding")
        self.case.setChecked(True)
        self.keep = QCheckBox("Keep the original name")
        self.keep.setChecked(True)
        g.addWidget(self.case, 4, 1)
        g.addWidget(self.keep, 5, 1)
        opts.box.addLayout(g)

        nrow = QHBoxLayout()
        self.num = QCheckBox("Numbering")
        self.start = QSpinBox()
        self.start.setRange(0, 999999)
        self.start.setValue(1)
        self.step = QSpinBox()
        self.step.setRange(1, 9999)
        self.step.setValue(1)
        self.pad = QSpinBox()
        self.pad.setRange(1, 8)
        self.pad.setValue(3)
        for sp in (self.start, self.step, self.pad):
            sp.setMaximumWidth(72)
        nrow.addWidget(self.num)
        for lab, w in (("start", self.start), ("step", self.step), ("digits", self.pad)):
            nrow.addWidget(W.label(lab, muted=True))
            nrow.addWidget(w)
        opts.box.addLayout(nrow)
        drow = QHBoxLayout()
        self.date = QCheckBox("Date")
        self.date_fmt = QComboBox()
        self.date_fmt.setEditable(True)
        self.date_fmt.setMinimumWidth(110)
        self.date_fmt.addItems(["YYYY-MM-DD", "YYYYMMDD", "DD-MM-YYYY", "YYYY-MM-DD_HH-mm"])
        self.date_src = QComboBox()
        self.date_src.addItems(["Today", "File modified date"])
        drow.addWidget(self.date)
        drow.addWidget(self.date_fmt, 1)
        drow.addWidget(self.date_src, 1)
        opts.box.addLayout(drow)
        opts.box.addStretch()
        opts.setMaximumWidth(470)
        cols.addWidget(opts, 4)

        prev = W.Card()
        self.count_label = W.label("", muted=True)
        prev.add_title("Preview", "list", self.count_label)
        self.table = W.make_table(["", "Original Name", "New Name", "Status"], stretch_col=2)
        self.table.setColumnWidth(0, 36)
        self.table.setColumnWidth(1, 135)
        self.table.setColumnWidth(3, 80)
        self.table.setMinimumHeight(330)
        self.table.itemChanged.connect(self._item_changed)
        prev.box.addWidget(self.table)
        self.empty = W.EmptyState("Load a folder or choose files to see the before/after preview.")
        prev.box.addWidget(self.empty)
        cols.addWidget(prev, 6)

        for w in (self.prefix, self.suffix, self.find, self.replace):
            w.textChanged.connect(self.update_preview)
        for w in (self.case, self.keep, self.num, self.date):
            w.toggled.connect(self.update_preview)
        for w in (self.start, self.step, self.pad):
            w.valueChanged.connect(self.update_preview)
        self.date_fmt.currentTextChanged.connect(self.update_preview)
        self.date_src.currentIndexChanged.connect(self.update_preview)

        self.progress = QProgressBar()
        self.progress.setVisible(False)
        self.body.addWidget(self.progress)
        self.result = W.label("", wrap=True)
        self.result.setVisible(False)
        self.body.addWidget(self.result)
        bar = QHBoxLayout()
        bar.addStretch()
        self.undo_btn = W.make_button("Undo last rename", None, "undo")
        self.undo_btn.setEnabled(False)
        self.undo_btn.clicked.connect(self.undo)
        self.cancel_btn = W.make_button("Cancel")
        self.cancel_btn.clicked.connect(self.cancel)
        self.go_btn = W.make_button("Rename Files", "primary", "check")
        self.go_btn.setEnabled(False)
        self.go_btn.clicked.connect(self.apply)
        for b in (self.undo_btn, self.cancel_btn, self.go_btn):
            bar.addWidget(b)
        self.body.addLayout(bar)
        self.body.addStretch()

    # -- loading files --------------------------------------------------------------
    def options(self) -> RenameOptions:
        return RenameOptions(
            prefix=self.prefix.text(),
            suffix=self.suffix.text(),
            find=self.find.text(),
            replace=self.replace.text(),
            case_sensitive=self.case.isChecked(),
            keep_name=self.keep.isChecked(),
            numbering=self.num.isChecked(),
            start=self.start.value(),
            step=self.step.value(),
            padding=self.pad.value(),
            date=self.date.isChecked(),
            date_format=self.date_fmt.currentText().strip() or "YYYY-MM-DD",
            date_source="modified" if self.date_src.currentIndex() == 1 else "today",
        )

    def load_folder(self) -> None:
        try:
            root = validate_directory(self.folder.text())
        except PathSafetyError as exc:
            W.show_error(self, "Cannot load this folder", str(exc))
            return
        exts = {
            ("." + e.strip().lstrip(".*").lower())
            for e in self.ext_filter.text().replace(";", ",").split(",")
            if e.strip()
        }
        files = [p for p in list_files(root) if not exts or p.suffix.lower() in exts]
        self._set_files(files)

    def choose_files(self) -> None:
        start = self.folder.text() or str(Path.home())
        names, _ = QFileDialog.getOpenFileNames(self, "Choose files to rename", start)
        if names:
            self.set_files([Path(n) for n in names])

    def set_files(self, files: list[Path]) -> None:
        """Public entry used by the file chooser (validates the parent folders)."""
        try:
            for parent in {p.parent for p in files}:
                validate_directory(parent)
        except PathSafetyError as exc:
            W.show_error(self, "Cannot rename these files", str(exc))
            return
        self._set_files(files)

    def _set_files(self, files: list[Path]) -> None:
        if len(files) > MAX_FILES:
            W.show_info(self, "Many files", f"Only the first {MAX_FILES} files are loaded.")
            files = files[:MAX_FILES]
        self.files = files
        self.result.setVisible(False)
        self.update_preview()

    # -- preview ------------------------------------------------------------------------
    def update_preview(self, *_args) -> None:
        self.plans = build_preview(self.files, self.options()) if self.files else []
        self._loading = True
        self.table.setRowCount(len(self.plans))
        bad_brush = QBrush(QColor("#F2DEDA"))
        for r, plan in enumerate(self.plans):
            chk = W.item("")
            chk.setFlags(
                Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled
                if plan.status == "ok"
                else Qt.ItemFlag.NoItemFlags
            )
            chk.setCheckState(
                Qt.CheckState.Checked if plan.include and plan.status == "ok" else Qt.CheckState.Unchecked
            )
            self.table.setItem(r, 0, chk)
            self.table.setItem(r, 1, W.item(plan.source.name, str(plan.source)))
            self.table.setItem(r, 2, W.item(plan.new_name))
            status = {"ok": "Ready", "unchanged": "No change"}.get(
                plan.status, BAD.get(plan.status, plan.status)
            )
            st = W.item(status, plan.message or status)
            self.table.setItem(r, 3, st)
            if plan.status in BAD:
                for c in range(1, 4):
                    self.table.item(r, c).setBackground(bad_brush)
        self._loading = False
        self.empty.setVisible(not self.plans)
        self.table.setVisible(bool(self.plans))
        self._update_summary()

    def _item_changed(self, it) -> None:
        if self._loading or it.column() != 0:
            return
        self.plans[it.row()].include = it.checkState() == Qt.CheckState.Checked
        self._update_summary()

    def _update_summary(self) -> None:
        ready = sum(1 for p in self.plans if p.can_apply)
        problems = sum(1 for p in self.plans if p.status in BAD)
        text = f"{len(self.plans)} file(s) · {ready} ready"
        if problems:
            text += f" · {problems} with problems"
        self.count_label.setText(text if self.plans else "")
        self.go_btn.setEnabled(ready > 0 and not self.progress.isVisible())
        self.go_btn.setText(f"Rename {ready} File{'s' if ready != 1 else ''}" if ready else "Rename Files")

    # -- apply -----------------------------------------------------------------------------
    def apply(self) -> None:
        todo = [p for p in self.plans if p.can_apply]
        if not todo:
            return
        problems = [p for p in self.plans if p.status in BAD]
        warn = (
            f"\n\n{len(problems)} file(s) with duplicate/invalid names will be skipped." if problems else ""
        )
        sample = "\n".join(f"{p.source.name}  →  {p.new_name}" for p in todo[:10])
        if not W.confirm(
            self,
            "Rename files?",
            f"{len(todo)} file(s) will be renamed.{warn}",
            sample + ("\n…" if len(todo) > 10 else ""),
            "Rename",
        ):
            return
        self._before = list(self.files)
        self.progress.setVisible(True)
        self.progress.setRange(0, len(todo))
        self.go_btn.setEnabled(False)
        self._job = rename_job(self.ctx, self.plans)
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
        if res.renamed:
            self.last_batch = res.batch_id
        status = "error" if res.failed else ("warning" if res.cancelled else "success")
        text = (
            f"{res.renamed} file(s) renamed"
            + (", cancelled" if res.cancelled else "")
            + (f", {len(res.failed)} failed" if res.failed else "")
        )
        detail = "\n".join(f"{p}: {m}" for p, m in res.failed[:30]) or None
        self.ctx.repos.activity.add("Bulk Renamer", status, text, error=detail)
        self.result.setText(("⚠ " if res.failed else "✓ ") + text + (("\n" + detail) if detail else ""))
        self.result.setVisible(True)
        self.undo_btn.setEnabled(bool(self.last_batch))
        # reload the files with their new names
        folder = self.folder.text()
        renamed = {str(p.source): p.target for p in self.plans if p.can_apply}
        self.files = [
            renamed.get(str(f), f) if (renamed.get(str(f)) and renamed[str(f)].exists()) else f
            for f in self.files
        ]
        self.update_preview()
        _ = folder

    @Slot(str)
    def _failed(self, message: str) -> None:
        self.progress.setVisible(False)
        self.ctx.repos.activity.add("Bulk Renamer", "error", "Renaming failed", error=message)
        W.show_error(self, "Renaming failed", message)
        self._update_summary()

    def cancel(self) -> None:
        if self._job and self.progress.isVisible():
            self._job.cancel()
            return
        self.files, self.plans = [], []
        self.update_preview()
        self.result.setVisible(False)

    def undo(self) -> None:
        if not self.last_batch:
            return
        if not W.confirm(self, "Undo rename", "Restore the original file names?", ok_text="Undo"):
            return
        res = undo_batch(self.last_batch, self.ctx.repos.journal)
        msg = f"Restored {res.restored} name(s)" + (
            f", {len(res.failed)} could not be restored" if res.failed else ""
        )
        self.ctx.repos.activity.add(
            "Undo: Bulk Renamer",
            "warning" if res.failed else "success",
            msg,
            error="\n".join(f"{p}: {m}" for p, m in res.failed) or None,
        )
        self.result.setText(msg)
        self.result.setVisible(True)
        if not res.failed:
            self.last_batch = None
            self.files = [f for f in getattr(self, "_before", []) if f.exists()]
            self.update_preview()
        self.undo_btn.setEnabled(bool(self.last_batch))
