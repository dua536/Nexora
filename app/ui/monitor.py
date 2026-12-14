"""Folder Monitor page: watch folders with Watchdog and apply saved rules to new files."""

from __future__ import annotations

from PySide6.QtCore import Slot
from PySide6.QtWidgets import QCheckBox, QComboBox, QHBoxLayout, QPlainTextEdit

from ..services.file_service import PathSafetyError, validate_directory
from ..services.monitor_service import MonitorEvent
from . import widgets as W
from .base_page import BasePage

ICON = {"started": "▶", "stopped": "■", "detected": "•", "processed": "✓", "skipped": "–", "incomplete": "…", "error": "✗"}


class MonitorPage(BasePage):
    key = "monitor"
    title = "Folder Monitor"
    subtitle = "Watch folders and run your saved rules on new files automatically (while NEXORA is open)."
    illustration = "folder"

    def __init__(self, ctx):
        super().__init__(ctx)
        top = QHBoxLayout()
        top.setSpacing(14)
        self.body.addLayout(top)

        status = W.Card()
        status.add_title("Status", "monitor")
        self.badge = W.StatusBadge("Stopped", "neutral")
        status.box.addWidget(self.badge)
        self.info = W.label("", muted=True, wrap=True)
        status.box.addWidget(self.info)
        row = QHBoxLayout()
        self.start_btn = W.make_button("Start Monitoring", "primary", "play")
        self.stop_btn = W.make_button("Stop", None, "stop")
        self.start_btn.clicked.connect(self.start)
        self.stop_btn.clicked.connect(self.stop)
        row.addWidget(self.start_btn)
        row.addWidget(self.stop_btn)
        status.box.addLayout(row)
        self.auto = QCheckBox("Start automatically when NEXORA opens")
        self.auto.toggled.connect(lambda on: self.ctx.repos.settings.set("monitor_autostart", on))
        status.box.addWidget(self.auto)
        status.box.addStretch()
        top.addWidget(status, 2)

        add = W.Card()
        add.add_title("Add a folder to watch", "plus")
        self.picker = W.FolderPicker("Folder to watch, e.g. Downloads")
        add.box.addWidget(self.picker)
        r = QHBoxLayout()
        self.recursive = QCheckBox("Include sub-folders")
        self.rule_combo = QComboBox()
        r.addWidget(self.recursive)
        r.addWidget(W.label("Apply:", muted=True))
        r.addWidget(self.rule_combo, 1)
        add.box.addLayout(r)
        btn = W.make_button("Add Folder", "primary", "plus")
        btn.clicked.connect(self.add_folder)
        add.box.addWidget(btn)
        add.box.addWidget(W.label("Files are only processed after they stop growing, so half-downloaded files are never touched.", muted=True, wrap=True))
        top.addWidget(add, 3)

        lst = W.Card()
        lst.add_title("Watched folders", "organizer")
        self.table = W.make_table(["Folder", "Sub-folders", "Rule", "Enabled", ""], stretch_col=0, row_height=46)
        self.table.setMinimumHeight(170)
        for c, w in ((1, 100), (2, 220), (3, 80), (4, 50)):
            self.table.setColumnWidth(c, w)
        lst.box.addWidget(self.table)
        self.empty = W.EmptyState("No folders yet. Add one above.")
        lst.box.addWidget(self.empty)
        self.body.addWidget(lst)

        log = W.Card()
        clear = W.make_button("Clear", "link")
        log.add_title("Live events", "activity", clear)
        self.log = QPlainTextEdit()
        self.log.setObjectName("codeView")
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(300)
        self.log.setMinimumHeight(170)
        clear.clicked.connect(self.log.clear)
        log.box.addWidget(self.log)
        self.body.addWidget(log)
        self.body.addStretch()
        ctx.bus.monitor_event.connect(self._on_event)

    # -- data ------------------------------------------------------------------------
    def refresh(self) -> None:
        self.auto.blockSignals(True)
        self.auto.setChecked(self.ctx.repos.settings.get_bool("monitor_autostart"))
        self.auto.blockSignals(False)
        rules = self.ctx.repos.rules.list()
        self.rule_combo.clear()
        self.rule_combo.addItem("All enabled “new file” rules", None)
        for rule in rules:
            self.rule_combo.addItem(rule.name, rule.id)
        cfgs = self.ctx.repos.monitors.list()
        self.table.setRowCount(len(cfgs))
        for r, cfg in enumerate(cfgs):
            self.table.setItem(r, 0, W.item(cfg.path))
            self.table.setItem(r, 1, W.item("Yes" if cfg.recursive else "No"))
            combo = QComboBox()
            combo.addItem("All enabled “new file” rules", None)
            for rule in rules:
                combo.addItem(rule.name, rule.id)
            combo.setCurrentIndex(max(0, combo.findData(cfg.rule_id)))
            combo.currentIndexChanged.connect(lambda _i, cid=cfg.id, cb=combo: self._set_rule(cid, cb.currentData()))
            self.table.setCellWidget(r, 2, W.cell_widget(combo))
            sw = W.ToggleSwitch(cfg.enabled)
            sw.toggled.connect(lambda on, cid=cfg.id: self._set_enabled(cid, on))
            self.table.setCellWidget(r, 3, W.cell_widget(sw))
            rm = W.tool_button("trash", "Remove folder", "#A5483B")
            rm.clicked.connect(lambda _=False, cid=cfg.id: self.remove_folder(cid))
            self.table.setCellWidget(r, 4, W.cell_widget(rm))
        self.table.setVisible(bool(cfgs))
        self.empty.setVisible(not cfgs)
        self._status()

    def _status(self) -> None:
        running = self.ctx.monitor.is_running
        self.badge.set("Running" if running else "Stopped", "success" if running else "neutral")
        self.start_btn.setEnabled(not running)
        self.stop_btn.setEnabled(running)
        if running:
            self.info.setText(f"Watching {len(self.ctx.monitor.watched)} folder(s). Files handled this session: {self.ctx.monitor.events_processed}.")
        else:
            self.info.setText("Monitoring is off. Add folders, make sure you have enabled rules, then press Start.")

    # -- actions -----------------------------------------------------------------------
    def add_folder(self) -> bool:
        try:
            path = validate_directory(self.picker.text())
        except PathSafetyError as exc:
            W.show_error(self, "Cannot watch this folder", str(exc))
            return False
        if any(c.path == str(path) for c in self.ctx.repos.monitors.list()):
            W.show_info(self, "Already added", "This folder is already in the list.")
            return False
        self.ctx.repos.monitors.add(str(path), self.recursive.isChecked(), self.rule_combo.currentData())
        self.picker.setText("")
        self._restart_if_running()
        self.refresh()
        return True

    def remove_folder(self, cfg_id: int) -> None:
        if W.confirm(self, "Remove folder", "Stop watching this folder? Files are not affected.", ok_text="Remove"):
            self.ctx.repos.monitors.delete(cfg_id)
            self._restart_if_running()
            self.refresh()

    def _set_rule(self, cfg_id: int, rule_id) -> None:
        self.ctx.repos.monitors.update(cfg_id, rule_id=rule_id)
        self._restart_if_running()

    def _set_enabled(self, cfg_id: int, on: bool) -> None:
        self.ctx.repos.monitors.update(cfg_id, enabled=on)
        self._restart_if_running()

    def _restart_if_running(self) -> None:
        if self.ctx.monitor.is_running:
            self.ctx.monitor.restart()
            self._status()

    def start(self) -> None:
        if not self.ctx.repos.rules.enabled_for_trigger("new_file") and not any(c.rule_id for c in self.ctx.repos.monitors.list()):
            W.show_info(self, "No active rules", "There are no enabled “New file detected” rules yet, so monitoring would not do anything. Create one in the Rule Builder first.")
            return
        problems = self.ctx.monitor.start()
        if problems:
            W.show_info(self, "Monitor", "\n".join(problems))
        self._status()

    def stop(self) -> None:
        self.ctx.monitor.stop()
        self._status()

    @Slot(object)
    def _on_event(self, ev: MonitorEvent) -> None:
        self.log.appendPlainText(f"{ev.time:%H:%M:%S}  {ICON.get(ev.kind, '•')}  {ev.message}")
        self._status()
