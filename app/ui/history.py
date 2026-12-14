"""Activity History: searchable log of everything NEXORA did, plus the undo journal."""

from __future__ import annotations

import csv
from datetime import datetime, timedelta

from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLineEdit,
    QPlainTextEdit,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ..services.file_service import undo_batch
from . import widgets as W
from .base_page import BasePage
from .format import full_time

SOURCES = [("All sources", "all"), ("Manual", "manual"), ("Folder monitor", "monitor"), ("Scheduler", "scheduler")]


class HistoryPage(BasePage):
    key = "history"
    title = "Activity History"
    subtitle = "Every task NEXORA has run, with results and error details."

    def __init__(self, ctx):
        super().__init__(ctx)
        self._rows = []
        tabs = QTabWidget()
        self.body.addWidget(tabs, 1)

        # ---- activity tab ----
        act = QWidget()
        al = QVBoxLayout(act)
        al.setContentsMargins(0, 10, 0, 0)
        bar = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search task, description or error…")
        self.status = QComboBox()
        for label, key in (("All statuses", "all"), ("Success", "success"), ("Error", "error"), ("Warning", "warning"), ("Info", "info")):
            self.status.addItem(label, key)
        self.source = QComboBox()
        for label, key in SOURCES:
            self.source.addItem(label, key)
        self.period = QComboBox()
        for label, days in (("All time", 0), ("Today", 1), ("Last 7 days", 7), ("Last 30 days", 30)):
            self.period.addItem(label, days)
        export = W.make_button("Export CSV", "soft", "download")
        export.clicked.connect(self.export_csv)
        for w in (self.search, self.status, self.source, self.period):
            bar.addWidget(w, 1 if w is self.search else 0)
        bar.addWidget(export)
        al.addLayout(bar)
        card = W.Card()
        self.table = W.make_table(["Timestamp", "Task", "Status", "Description"], stretch_col=3)
        self.table.setMinimumHeight(300)
        self.table.setColumnWidth(0, 160)
        self.table.setColumnWidth(1, 220)
        self.table.setColumnWidth(2, 120)
        self.table.itemSelectionChanged.connect(self._show_detail)
        card.box.addWidget(self.table)
        self.empty = W.EmptyState("")
        card.box.addWidget(self.empty)
        self.count = W.label("", muted=True)
        card.box.addWidget(self.count)
        al.addWidget(card)
        self.detail = QPlainTextEdit()
        self.detail.setObjectName("codeView")
        self.detail.setReadOnly(True)
        self.detail.setPlaceholderText("Select an entry to see its full description and error details.")
        self.detail.setMaximumHeight(130)
        al.addWidget(self.detail)
        tabs.addTab(act, "Activity")

        # ---- journal tab ----
        jr = QWidget()
        jl = QVBoxLayout(jr)
        jl.setContentsMargins(0, 10, 0, 0)
        jl.addWidget(W.label("Moves and renames can be undone here. Undo never overwrites a file and never deletes anything.", muted=True, wrap=True))
        jcard = W.Card()
        self.jtable = W.make_table(["Time", "Operation", "Files", "Undone", "Undo"], stretch_col=1, row_height=46)
        self.jtable.setMinimumHeight(300)
        for c, w in ((0, 160), (2, 80), (3, 80), (4, 120)):
            self.jtable.setColumnWidth(c, w)
        jcard.box.addWidget(self.jtable)
        self.jempty = W.EmptyState("No file operations recorded yet.")
        jcard.box.addWidget(self.jempty)
        jl.addWidget(jcard)
        tabs.addTab(jr, "Undo journal")
        self.tabs = tabs

        self.search.textChanged.connect(self.refresh)
        for c in (self.status, self.source, self.period):
            c.currentIndexChanged.connect(self.refresh)

    def set_filters(self, status: str | None = None, search: str | None = None) -> None:
        self.tabs.setCurrentIndex(0)
        if status is not None:
            self.status.setCurrentIndex(max(0, self.status.findData(status)))
        else:
            self.status.setCurrentIndex(0)
        self.search.setText(search or "")
        self.refresh()

    def _filtered(self):
        days = self.period.currentData()
        since = None
        if days:
            since = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=days - 1)
        return self.ctx.repos.activity.list(self.search.text(), self.status.currentData(), self.source.currentData(), 1000, since)

    def refresh(self) -> None:
        self._rows = self._filtered()
        self.table.setRowCount(len(self._rows))
        for r, a in enumerate(self._rows):
            self.table.setItem(r, 0, W.item(full_time(a.timestamp)))
            self.table.setItem(r, 1, W.item(a.task_name))
            self.table.setCellWidget(r, 2, W.cell_widget(W.status_badge(a.status)))
            self.table.setItem(r, 3, W.item((a.description or "").replace("\n", " "), a.description or ""))
        total = sum(self.ctx.repos.activity.counts().values())
        self.table.setVisible(bool(self._rows))
        self.empty.setVisible(not self._rows)
        self.empty.setText("No activity recorded yet." if total == 0 else "No entries match the current filters.")
        self.count.setText(f"Showing {len(self._rows)} of {total} entries" if self._rows else "")
        self._refresh_journal()

    def _show_detail(self) -> None:
        row = self.table.currentRow()
        if 0 <= row < len(self._rows):
            a = self._rows[row]
            text = f"{a.task_name}  ·  {full_time(a.timestamp)}  ·  {a.status}  ·  source: {a.source}\n\n{a.description or ''}"
            if a.error:
                text += f"\n\nError details:\n{a.error}"
            self.detail.setPlainText(text)

    def on_data_changed(self, kind: str) -> None:
        if kind in ("activity", "journal"):
            self.refresh()

    def export_csv(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Export activity", "autopilot_activity.csv", "CSV files (*.csv)")
        if not path:
            return
        try:
            with open(path, "w", newline="", encoding="utf-8-sig") as fh:
                w = csv.writer(fh)
                w.writerow(["Timestamp", "Task", "Status", "Source", "Description", "Error"])
                for a in self._rows:
                    w.writerow([full_time(a.timestamp), a.task_name, a.status, a.source, a.description, a.error or ""])
            W.show_info(self, "Export", f"Exported {len(self._rows)} entries.")
        except OSError as exc:
            W.show_error(self, "Export failed", str(exc))

    # -- journal ---------------------------------------------------------------------------
    def _refresh_journal(self) -> None:
        batches = [b for b in self.ctx.repos.journal.batches(100)]
        self.jtable.setRowCount(len(batches))
        for r, b in enumerate(batches):
            self.jtable.setItem(r, 0, W.item(full_time(b["timestamp"])))
            self.jtable.setItem(r, 1, W.item(b["label"] or "File operation"))
            self.jtable.setItem(r, 2, W.item(str(b["total"])))
            self.jtable.setItem(r, 3, W.item(str(b["undone"])))
            btn = W.make_button("Undo", "soft", "undo")
            btn.setEnabled(b["done"] > 0 and b["undoable"] > 0)
            if b["undoable"] == 0:
                btn.setToolTip("Copies cannot be undone automatically (files are never deleted).")
            btn.clicked.connect(lambda _=False, bid=b["batch_id"], lbl=b["label"]: self.undo(bid, lbl))
            self.jtable.setCellWidget(r, 4, W.cell_widget(btn))
        self.jtable.setVisible(bool(batches))
        self.jempty.setVisible(not batches)

    def undo(self, batch_id: str, label: str) -> None:
        if not W.confirm(self, "Undo operation", f"Move the files from “{label or 'this operation'}” back to where they were?", ok_text="Undo"):
            return
        res = undo_batch(batch_id, self.ctx.repos.journal)
        msg = f"Restored {res.restored} file(s)" + (f", {len(res.failed)} could not be restored" if res.failed else "")
        self.ctx.repos.activity.add(f"Undo: {label or 'file operation'}", "warning" if res.failed else "success", msg,
                                    error="\n".join(f"{p}: {m}" for p, m in res.failed) or None)
        if res.failed:
            W.show_info(self, "Undo", msg, "\n".join(f"{p}: {m}" for p, m in res.failed))
        self.refresh()
