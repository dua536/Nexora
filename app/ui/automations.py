"""Automations: overview of all saved rules with search, filter, enable/disable, run, edit, delete."""

from __future__ import annotations

from PySide6.QtCore import Slot
from PySide6.QtWidgets import QComboBox, QFileDialog, QHBoxLayout, QLineEdit

from ..core.rule_validator import TRIGGER_LABELS
from ..workers.file_worker import rule_job
from . import widgets as W
from .base_page import BasePage
from .format import rel_time


class AutomationsPage(BasePage):
    key = "automations"
    title = "Automations"
    subtitle = "All your saved automation rules and how they last ran."

    def __init__(self, ctx):
        super().__init__(ctx)
        self._job = None
        bar = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search automations…")
        self.search.textChanged.connect(self.refresh)
        self.filter = QComboBox()
        for label, key in (("All", "all"), ("Enabled", "enabled"), ("Disabled", "disabled"), ("Failed last run", "failed")):
            self.filter.addItem(label, key)
        self.filter.currentIndexChanged.connect(self.refresh)
        new = W.make_button("New Rule", "primary", "plus")
        new.clicked.connect(self._new)
        bar.addWidget(self.search, 1)
        bar.addWidget(self.filter)
        bar.addWidget(new)
        self.body.addLayout(bar)

        card = W.Card()
        self.table = W.make_table(["Name", "Trigger", "What it does", "Last run", "Status", "Enabled", "Actions"], stretch_col=2, row_height=48)
        self.table.setMinimumHeight(360)
        for col, w in ((0, 190), (1, 130), (3, 110), (4, 120), (5, 80), (6, 130)):
            self.table.setColumnWidth(col, w)
        card.box.addWidget(self.table)
        self.empty = W.EmptyState("")
        card.box.addWidget(self.empty)
        self.body.addWidget(card)
        self.body.addStretch()

    def set_search(self, text: str) -> None:
        self.search.setText(text)

    def _new(self) -> None:
        if self.navigate_cb:
            self.navigate_cb("rules")
        self.window().pages["rules"].reset()  # type: ignore[attr-defined]

    def refresh(self) -> None:
        rules = self.ctx.repos.rules.list(self.search.text(), self.filter.currentData())
        self.table.setRowCount(len(rules))
        for r, rule in enumerate(rules):
            try:
                summary = self.ctx.repos.rules.to_spec(rule).summary().split(" · ", 1)[1]
            except Exception:
                summary = "Invalid rule"
            self.table.setItem(r, 0, W.item(rule.name, rule.description))
            self.table.setItem(r, 1, W.item(TRIGGER_LABELS.get(rule.trigger, rule.trigger)))
            self.table.setItem(r, 2, W.item(summary))
            self.table.setItem(r, 3, W.item(rel_time(rule.last_run_at) if rule.last_run_at else "Never", rule.last_message or ""))
            badge = W.status_badge(rule.last_status, None if rule.last_status else "Never run")
            badge.setToolTip(rule.last_message or "")
            self.table.setCellWidget(r, 4, W.cell_widget(badge))
            sw = W.ToggleSwitch(rule.enabled)
            sw.toggled.connect(lambda on, rid=rule.id: self.ctx.repos.rules.set_enabled(rid, on))
            self.table.setCellWidget(r, 5, W.cell_widget(sw))
            holder = QHBoxLayout()
            run = W.tool_button("play", "Run now on a folder")
            run.clicked.connect(lambda _=False, rid=rule.id: self.run_rule(rid))
            ed = W.tool_button("edit", "Edit in Rule Builder")
            ed.clicked.connect(lambda _=False, rid=rule.id: self.edit_rule(rid))
            de = W.tool_button("trash", "Delete rule", "#A5483B")
            de.clicked.connect(lambda _=False, rid=rule.id, nm=rule.name: self.delete_rule(rid, nm))
            from PySide6.QtWidgets import QWidget
            w = QWidget()
            holder = QHBoxLayout(w)
            holder.setContentsMargins(4, 0, 4, 0)
            holder.setSpacing(0)
            for b in (run, ed, de):
                holder.addWidget(b)
            self.table.setCellWidget(r, 6, w)
        self.table.setVisible(bool(rules))
        total = self.ctx.repos.rules.counts()[0]
        self.empty.setVisible(not rules)
        self.empty.setText("No automations yet. Create one in the Rule Builder or ask the AI Assistant." if total == 0 else "No automations match your search.")

    def on_data_changed(self, kind: str) -> None:
        if kind == "rules":
            self.refresh()

    # -- actions ---------------------------------------------------------------------------
    def edit_rule(self, rule_id: int) -> None:
        if self.navigate_cb:
            self.navigate_cb("rules")
        self.window().pages["rules"].edit_rule(rule_id)  # type: ignore[attr-defined]

    def delete_rule(self, rule_id: int, name: str) -> None:
        if W.confirm(self, "Delete automation", f"Delete “{name}”? Your files are not affected.", ok_text="Delete"):
            self.ctx.repos.rules.delete(rule_id)
            self.refresh()

    def run_rule(self, rule_id: int) -> None:
        rule = self.ctx.repos.rules.get(rule_id)
        if rule is None:
            return
        folder = rule.source_folder or QFileDialog.getExistingDirectory(self, f"Run “{rule.name}” on which folder?")
        if not folder:
            return
        try:
            planned = self.ctx.engine.preview_folder(rule, folder)
        except Exception as exc:
            W.show_error(self, "Cannot run this rule", str(exc))
            return
        if not planned:
            W.show_info(self, "Nothing to do", "No files in this folder match the rule.")
            return
        lines = "\n".join(f"{p.source.name}  →  {p.destination}" for p in planned[:15])
        if not W.confirm(self, "Run rule?", f"“{rule.name}” will process {len(planned)} file(s).", lines, "Run"):
            return
        self._job = rule_job(self.ctx, rule, folder)
        self._job.finished.connect(self._run_done)
        self._job.failed.connect(self._run_failed)
        self._job.start()

    @Slot(object)
    def _run_done(self, res) -> None:
        self.refresh()
        W.show_info(self, "Rule finished", res.summary, "\n".join(f"{p}: {m}" for p, m in res.failed))

    @Slot(str)
    def _run_failed(self, message: str) -> None:
        self.refresh()
        W.show_error(self, "Rule failed", message)
