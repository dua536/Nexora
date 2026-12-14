"""Scheduler page (APScheduler): one-time, daily and weekly tasks with execution history."""

from __future__ import annotations

from PySide6.QtCore import QDateTime, QTime
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDateTimeEdit,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLineEdit,
    QStackedWidget,
    QTimeEdit,
    QVBoxLayout,
    QWidget,
)

from ..database.models import ScheduledTask
from ..services.scheduler_service import DAY_NAMES, TASK_TYPES, ScheduleError, describe_schedule
from . import widgets as W
from .base_page import BasePage
from .format import full_time, when_text


class TaskDialog(QDialog):
    def __init__(self, ctx, parent=None, task: ScheduledTask | None = None):
        super().__init__(parent)
        self.ctx, self.task = ctx, task
        self.setWindowTitle("Edit scheduled task" if task else "New scheduled task")
        self.setMinimumWidth(520)
        lay = QVBoxLayout(self)
        lay.setSpacing(10)
        self.name = QLineEdit(task.name if task else "")
        self.name.setPlaceholderText("Task name, e.g. Daily Backup")
        lay.addWidget(W.label("Task name"))
        lay.addWidget(self.name)
        self.type = QComboBox()
        for k, v in TASK_TYPES.items():
            self.type.addItem(v, k)
        lay.addWidget(W.label("What should it do?"))
        lay.addWidget(self.type)

        self.stack = QStackedWidget()
        # rule
        p_rule = QWidget()
        pl = QVBoxLayout(p_rule)
        pl.setContentsMargins(0, 0, 0, 0)
        self.rule = QComboBox()
        for rule in ctx.repos.rules.list():
            self.rule.addItem(rule.name, rule.id)
        self.rule_folder = W.FolderPicker("Folder to run the rule on")
        pl.addWidget(W.label("Rule"))
        pl.addWidget(self.rule)
        pl.addWidget(W.label("Folder"))
        pl.addWidget(self.rule_folder)
        # organize
        p_org = QWidget()
        pl = QVBoxLayout(p_org)
        pl.setContentsMargins(0, 0, 0, 0)
        self.org_folder = W.FolderPicker("Folder to organise")
        self.org_ack = QCheckBox(
            "I understand files are moved automatically without a preview (every move can be undone from Activity History)"
        )
        pl.addWidget(W.label("Folder"))
        pl.addWidget(self.org_folder)
        pl.addWidget(self.org_ack)
        # backup
        p_bk = QWidget()
        pl = QVBoxLayout(p_bk)
        pl.setContentsMargins(0, 0, 0, 0)
        self.bk_src = W.FolderPicker("Folder to back up")
        self.bk_dst = W.FolderPicker("Backup destination")
        pl.addWidget(W.label("Source folder"))
        pl.addWidget(self.bk_src)
        pl.addWidget(W.label("Destination"))
        pl.addWidget(self.bk_dst)
        for p in (p_rule, p_org, p_bk):
            self.stack.addWidget(p)
        lay.addWidget(self.stack)
        self.type.currentIndexChanged.connect(lambda i: self.stack.setCurrentIndex(i))

        lay.addWidget(W.h_line())
        self.stype = QComboBox()
        for k, v in (("once", "One time"), ("daily", "Every day"), ("weekly", "Every week")):
            self.stype.addItem(v, k)
        lay.addWidget(W.label("When?"))
        lay.addWidget(self.stype)
        self.sstack = QStackedWidget()
        self.dt = QDateTimeEdit(QDateTime.currentDateTime().addSecs(3600))
        self.dt.setCalendarPopup(True)
        self.dt.setDisplayFormat("yyyy-MM-dd HH:mm")
        self.dt.setMinimumDateTime(QDateTime.currentDateTime())
        self.t_daily = QTimeEdit(QTime(9, 0))
        self.t_daily.setDisplayFormat("HH:mm")
        wk = QWidget()
        wl = QVBoxLayout(wk)
        wl.setContentsMargins(0, 0, 0, 0)
        days = QHBoxLayout()
        self.days = [QCheckBox(d) for d in DAY_NAMES]
        for c in self.days:
            days.addWidget(c)
        self.t_weekly = QTimeEdit(QTime(9, 0))
        self.t_weekly.setDisplayFormat("HH:mm")
        wl.addLayout(days)
        wl.addWidget(self.t_weekly)
        for w in (self.dt, self.t_daily, wk):
            self.sstack.addWidget(w)
        lay.addWidget(self.sstack)
        self.stype.currentIndexChanged.connect(lambda i: self.sstack.setCurrentIndex(i))
        self.error = W.label("", wrap=True)
        self.error.setStyleSheet("color:#A5483B;")
        lay.addWidget(self.error)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)
        self.fields: dict = {}
        if task:
            self._load(task)

    def _load(self, t: ScheduledTask) -> None:
        self.type.setCurrentIndex(self.type.findData(t.task_type))
        p = t.params or {}
        self.rule.setCurrentIndex(max(0, self.rule.findData(t.rule_id)))
        self.rule_folder.setText(p.get("folder", "")) if t.task_type == "rule" else None
        self.org_folder.setText(p.get("folder", "")) if t.task_type == "organize" else None
        self.org_ack.setChecked(t.task_type == "organize")
        self.bk_src.setText(p.get("source", ""))
        self.bk_dst.setText(p.get("destination", ""))
        self.stype.setCurrentIndex(self.stype.findData(t.schedule_type))
        if t.run_at:
            self.dt.setMinimumDateTime(QDateTime(2000, 1, 1, 0, 0))
            self.dt.setDateTime(QDateTime(t.run_at))
        h, m = (int(x) for x in (t.time_of_day or "09:00").split(":"))
        self.t_daily.setTime(QTime(h, m))
        self.t_weekly.setTime(QTime(h, m))
        chosen = {int(x) for x in (t.weekdays or "").split(",") if x != ""}
        for i, c in enumerate(self.days):
            c.setChecked(i in chosen)

    def collect(self) -> dict:
        ttype, stype = self.type.currentData(), self.stype.currentData()
        params, rule_id = {}, None
        if ttype == "rule":
            rule_id = self.rule.currentData()
            params = {"folder": self.rule_folder.text()}
        elif ttype == "organize":
            params = {"folder": self.org_folder.text()}
        else:
            params = {"source": self.bk_src.text(), "destination": self.bk_dst.text(), "verify": True}
        t = (self.t_daily if stype == "daily" else self.t_weekly).time()
        return {
            "name": self.name.text().strip(),
            "task_type": ttype,
            "rule_id": rule_id,
            "params": params,
            "schedule_type": stype,
            "run_at": self.dt.dateTime().toPython().replace(second=0, microsecond=0)
            if stype == "once"
            else None,
            "time_of_day": t.toString("HH:mm") if stype != "once" else "00:00",
            "weekdays": ",".join(str(i) for i, c in enumerate(self.days) if c.isChecked())
            if stype == "weekly"
            else "",
        }

    def _accept(self) -> None:
        if self.type.currentData() == "organize" and not self.org_ack.isChecked():
            self.error.setText("Please tick the box to confirm automatic organising.")
            return
        self.fields = self.collect()
        self.accept()


class SchedulerPage(BasePage):
    key = "scheduler"
    title = "Scheduler"
    subtitle = "Run rules, organise folders or create backups automatically (while NEXORA is open)."

    def __init__(self, ctx):
        super().__init__(ctx)
        add = W.make_button("Add Task", "primary", "plus")
        add.clicked.connect(self.add_task)
        self.header.actions.addWidget(add)

        card = W.Card()
        self.table = W.make_table(
            ["Task Name", "Type", "Schedule", "Next Run", "Last Result", "Enabled", "Actions"],
            stretch_col=0,
            row_height=48,
        )
        self.table.setMinimumHeight(240)
        for c, w in ((1, 150), (2, 170), (3, 140), (4, 150), (5, 80), (6, 130)):
            self.table.setColumnWidth(c, w)
        card.box.addWidget(self.table)
        self.empty = W.EmptyState("No scheduled tasks yet. Press “Add Task” to create one.")
        card.box.addWidget(self.empty)
        self.body.addWidget(card)

        hist = W.Card()
        hist.add_title("Execution history", "history")
        self.hist = W.make_table(["Time", "Task", "Result", "Details"], stretch_col=3)
        self.hist.setMinimumHeight(190)
        self.hist.setColumnWidth(0, 150)
        self.hist.setColumnWidth(1, 200)
        self.hist.setColumnWidth(2, 115)
        hist.box.addWidget(self.hist)
        self.hist_empty = W.EmptyState("Nothing has run on a schedule yet.")
        hist.box.addWidget(self.hist_empty)
        self.body.addWidget(hist)
        self.body.addStretch()

    def refresh(self) -> None:
        sched = self.ctx.scheduler
        tasks = self.ctx.repos.schedules.list()
        self.table.setRowCount(len(tasks))
        for r, t in enumerate(tasks):
            nxt = sched.next_run(t.id)
            self.table.setItem(r, 0, W.item(t.name))
            self.table.setItem(r, 1, W.item(TASK_TYPES.get(t.task_type, t.task_type)))
            self.table.setItem(r, 2, W.item(describe_schedule(t)))
            self.table.setItem(r, 3, W.item(when_text(nxt) if nxt else ("Paused" if not t.enabled else "—")))
            res = W.status_badge(t.last_status, None if t.last_status else "Not run yet")
            res.setToolTip(t.last_message or "")
            self.table.setCellWidget(r, 4, W.cell_widget(res))
            sw = W.ToggleSwitch(t.enabled)
            sw.setToolTip("Pause / resume")
            sw.toggled.connect(lambda on, tid=t.id: self.toggle(tid, on))
            self.table.setCellWidget(r, 5, W.cell_widget(sw))
            holder = QWidget()
            hl = QHBoxLayout(holder)
            hl.setContentsMargins(4, 0, 4, 0)
            hl.setSpacing(0)
            run = W.tool_button("play", "Run now")
            run.clicked.connect(lambda _=False, tid=t.id: self.run_now(tid))
            ed = W.tool_button("edit", "Edit")
            ed.clicked.connect(lambda _=False, tid=t.id: self.edit_task(tid))
            de = W.tool_button("trash", "Delete", "#A5483B")
            de.clicked.connect(lambda _=False, tid=t.id, nm=t.name: self.delete_task(tid, nm))
            for b in (run, ed, de):
                hl.addWidget(b)
            self.table.setCellWidget(r, 6, holder)
        self.table.setVisible(bool(tasks))
        self.empty.setVisible(not tasks)

        acts = self.ctx.repos.activity.list(source="scheduler", limit=40)
        self.hist.setRowCount(len(acts))
        for r, a in enumerate(acts):
            self.hist.setItem(r, 0, W.item(full_time(a.timestamp)))
            self.hist.setItem(r, 1, W.item(a.task_name.removeprefix("Scheduled: ")))
            self.hist.setCellWidget(r, 2, W.cell_widget(W.status_badge(a.status)))
            self.hist.setItem(
                r, 3, W.item(a.description or "", (a.description or "") + ("\n" + a.error if a.error else ""))
            )
        self.hist.setVisible(bool(acts))
        self.hist_empty.setVisible(not acts)

    def on_data_changed(self, kind: str) -> None:
        if kind in ("schedules", "activity"):
            self.refresh()

    # -- actions -----------------------------------------------------------------------
    def _save_dialog(self, task: ScheduledTask | None) -> bool:
        dlg = TaskDialog(self.ctx, self, task)
        while dlg.exec() == QDialog.DialogCode.Accepted:
            try:
                if task:
                    self.ctx.scheduler.update_task(task.id, **dlg.fields)
                else:
                    self.ctx.scheduler.add_task(**dlg.fields)
                self.refresh()
                return True
            except ScheduleError as exc:
                dlg.error.setText(str(exc))
            except Exception as exc:
                dlg.error.setText(f"Could not save: {exc}")
        return False

    def add_task(self) -> None:
        self._save_dialog(None)

    def edit_task(self, task_id: int) -> None:
        task = self.ctx.repos.schedules.get(task_id)
        if task:
            self._save_dialog(task)

    def delete_task(self, task_id: int, name: str) -> None:
        if W.confirm(self, "Delete task", f"Delete the scheduled task “{name}”?", ok_text="Delete"):
            self.ctx.scheduler.delete_task(task_id)
            self.refresh()

    def toggle(self, task_id: int, on: bool) -> None:
        try:
            self.ctx.scheduler.set_enabled(task_id, on)
        except ScheduleError as exc:
            W.show_info(self, "Scheduler", str(exc))
        self.refresh()

    def run_now(self, task_id: int) -> None:
        task = self.ctx.repos.schedules.get(task_id)
        if not task or not W.confirm(self, "Run now", f"Run “{task.name}” right now?", ok_text="Run"):
            return
        from ..workers.file_worker import QtJob

        self._job = QtJob(self.ctx.tasks, "scheduled-run", lambda t, p: self.ctx.scheduler.run_now(task_id))
        self._job.finished.connect(lambda _r: None)
        self._job.start()
