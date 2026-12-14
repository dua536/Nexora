"""Dashboard: real statistics from SQLite, activity chart, quick actions, recent activity, schedule, status."""

from __future__ import annotations

from datetime import datetime, timedelta

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QVBoxLayout

from ..config import APP_VERSION
from ..services.scheduler_service import describe_schedule
from . import icons
from . import widgets as W
from .base_page import BasePage
from .charts import LineChart
from .format import rel_time, when_text


class StatCard(W.Card):
    def __init__(self, icon_name: str, label_text: str):
        super().__init__(name="statCard", margins=(16, 14, 16, 14))
        row = QHBoxLayout()
        row.setSpacing(12)
        self.box.addLayout(row)
        circle = QLabel()
        circle.setFixedSize(46, 46)
        circle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        circle.setStyleSheet("background:#EAE4DC;border-radius:23px;")
        circle.setPixmap(icons.pixmap(icon_name, "#705D50", 24))
        row.addWidget(circle)
        col = QVBoxLayout()
        col.setSpacing(0)
        self.value = W.label("0", "statValue")
        self.caption = W.label(label_text, "statLabel")
        col.addWidget(self.value)
        col.addWidget(self.caption)
        row.addLayout(col, 1)
        self.delta = W.label("", "statDelta")
        self.delta.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignRight)
        row.addWidget(self.delta, 0, Qt.AlignmentFlag.AlignTop)

    def set(self, value: int, delta: str = "", bad: bool = False) -> None:
        self.value.setText(str(value))
        self.delta.setText(delta)
        self.delta.setStyleSheet("color:#A5483B;" if bad else "")


class QuickCard(QFrame):
    clicked = Signal()

    def __init__(self, icon_name: str, title: str, subtitle: str):
        super().__init__()
        self.setObjectName("quickCard")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 12, 10, 12)
        lay.setSpacing(3)
        lay.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ic = QLabel()
        ic.setPixmap(icons.pixmap(icon_name, "#705D50", 26))
        ic.setAlignment(Qt.AlignmentFlag.AlignCenter)
        t = W.label(title)
        t.setStyleSheet("font-weight:600;")
        t.setAlignment(Qt.AlignmentFlag.AlignCenter)
        s = W.label(subtitle, muted=True)
        s.setAlignment(Qt.AlignmentFlag.AlignCenter)
        s.setStyleSheet("font-size:11px;")
        for w in (ic, t, s):
            lay.addWidget(w)
        self.setMinimumHeight(92)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit()


class DashboardPage(BasePage):
    key = "dashboard"
    navigate = Signal(str)

    def __init__(self, ctx):
        self.navigate_cb = None
        super().__init__(ctx)
        self.header.hide()
        self.body.setContentsMargins(20, 18, 20, 18)
        self._build()

    # -- layout -----------------------------------------------------------
    def _build(self) -> None:
        banner = W.Card(name="banner", margins=(22, 16, 22, 16))
        row = QHBoxLayout()
        banner.box.addLayout(row)
        logo = QLabel()
        logo.setPixmap(icons.image_pixmap("logo", 56))
        row.addWidget(logo)
        col = QVBoxLayout()
        col.setSpacing(2)
        self.welcome = W.label("", "welcome")
        col.addWidget(self.welcome)
        col.addWidget(W.label("Your smart automation assistant is ready to help.", muted=True))
        row.addLayout(col, 1)
        row.addWidget(W.label("Powered by intelligent\nworkflows.", "tagline"), 0, Qt.AlignmentFlag.AlignRight)
        self.body.addWidget(banner)

        stats = QHBoxLayout()
        stats.setSpacing(14)
        self.s_total = StatCard("layers", "Total Automations")
        self.s_enabled = StatCard("check-circle", "Enabled")
        self.s_done = StatCard("flag", "Tasks Completed")
        self.s_failed = StatCard("alert-circle", "Failed Tasks")
        for s in (self.s_total, self.s_enabled, self.s_done, self.s_failed):
            stats.addWidget(s, 1)
        self.body.addLayout(stats)

        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(14)
        self.body.addLayout(grid)

        # activity chart
        chart_card = W.Card()
        self.range = QComboBox()
        self.range.addItem("Last 7 Days", 7)
        self.range.addItem("Last 14 Days", 14)
        self.range.addItem("Last 30 Days", 30)
        self.range.currentIndexChanged.connect(self.refresh)
        chart_card.add_title("Activity Overview", "activity", self.range)
        self.chart = LineChart()
        chart_card.box.addWidget(self.chart, 1)
        grid.addWidget(chart_card, 0, 0)

        # quick actions
        qa = W.Card()
        qa.add_title("Quick Actions", "automations")
        qgrid = QGridLayout()
        qgrid.setSpacing(10)
        for i, (ic, title, sub, target) in enumerate([
            ("organizer", "Organize Files", "Sort & Categorize", "organizer"),
            ("renamer", "Rename Files", "Bulk Rename", "renamer"),
            ("plus", "Create Rule", "Automate Tasks", "rules"),
            ("database", "Backup Now", "Protect Your Data", "backup"),
        ]):
            card = QuickCard(ic, title, sub)
            card.clicked.connect(lambda t=target: self._go(t))
            qgrid.addWidget(card, i // 2, i % 2)
        qa.box.addLayout(qgrid)
        qa.box.addStretch()
        grid.addWidget(qa, 0, 1)

        # recent activity
        self.recent_card = W.Card()
        link = W.make_button("View All  →", "link")
        link.clicked.connect(lambda: self._go("history"))
        self.recent_card.add_title("Recent Activity", "history", link)
        self.recent_list = QVBoxLayout()
        self.recent_list.setSpacing(9)
        self.recent_card.box.addLayout(self.recent_list)
        self.recent_card.box.addStretch()
        grid.addWidget(self.recent_card, 0, 2)

        # upcoming
        self.up_card = W.Card()
        link2 = W.make_button("View All  →", "link")
        link2.clicked.connect(lambda: self._go("scheduler"))
        self.up_card.add_title("Upcoming Scheduled Tasks", "scheduler", link2)
        self.up_list = QVBoxLayout()
        self.up_list.setSpacing(8)
        self.up_card.box.addLayout(self.up_list)
        self.up_card.box.addStretch()
        grid.addWidget(self.up_card, 1, 0, 1, 2)

        # status
        self.status_card = W.Card()
        self.status_card.add_title("Application Status")
        srow = QHBoxLayout()
        self.status_card.box.addLayout(srow)
        scol = QVBoxLayout()
        scol.setSpacing(5)
        hl = QHBoxLayout()
        self.status_icon = QLabel()
        hl.addWidget(self.status_icon)
        self.status_title = W.label("", "sectionTitle")
        hl.addWidget(self.status_title, 1)
        scol.addLayout(hl)
        self.status_lines = QVBoxLayout()
        self.status_lines.setSpacing(3)
        scol.addLayout(self.status_lines)
        srow.addLayout(scol, 1)
        lap = QLabel()
        lap.setPixmap(icons.image_pixmap("laptop", 70))
        srow.addWidget(lap, 0, Qt.AlignmentFlag.AlignBottom)
        self.version_label = W.label(f"Version {APP_VERSION} · Ready to automate!", muted=True)
        self.status_card.box.addWidget(self.version_label)
        grid.addWidget(self.status_card, 1, 2)

        grid.setColumnStretch(0, 5)
        grid.setColumnStretch(1, 4)
        grid.setColumnStretch(2, 4)
        self.body.addStretch()

    def _go(self, key: str) -> None:
        if self.navigate_cb:
            self.navigate_cb(key)

    # -- data ---------------------------------------------------------------
    @staticmethod
    def _clear(layout) -> None:
        while layout.count():
            item = layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()
            elif item.layout():
                DashboardPage._clear(item.layout())

    def refresh(self) -> None:
        repos = self.ctx.repos
        self.welcome.setText(f"Welcome back, {repos.settings.get('username') or 'User'}!")
        total, enabled = repos.rules.counts()
        counts = repos.activity.counts()
        today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
        week = today - timedelta(days=6)
        new_week = repos.rules.created_since(week)
        self.s_total.set(total, f"+{new_week} this week" if new_week else "")
        self.s_enabled.set(enabled, f"{round(100 * enabled / total)}%" if total else "")
        done_today = repos.activity.count_since(today, "success")
        fail_today = repos.activity.count_since(today, "error")
        self.s_done.set(counts.get("success", 0), f"+{done_today} today" if done_today else "")
        self.s_failed.set(counts.get("error", 0), f"{fail_today} today" if fail_today else "", bad=True)

        days = self.range.currentData() or 7
        data = repos.activity.per_day(days)
        fmt = "%a" if days == 7 else "%d %b"
        self.chart.set_data([d.strftime(fmt) for d, _ in data], [n for _, n in data])

        self._fill_recent()
        self._fill_upcoming()
        self._fill_status()

    def _fill_recent(self) -> None:
        self._clear(self.recent_list)
        rows = self.ctx.repos.activity.list(limit=6)
        if not rows:
            self.recent_list.addWidget(W.EmptyState("Nothing has happened yet.\nRun an automation and it will show up here."))
            return
        palette = {"success": ("check-circle", "#5E7D58"), "error": ("alert-circle", "#B5483B"),
                   "warning": ("alert-circle", "#B88A2E"), "info": ("info", "#857B72")}
        for a in rows:
            r = QHBoxLayout()
            ic, color = palette.get(a.status, palette["info"])
            lab = QLabel()
            lab.setPixmap(icons.pixmap(ic, color, 18))
            r.addWidget(lab)
            col = QVBoxLayout()
            col.setSpacing(0)
            title = W.label(a.task_name)
            title.setToolTip(a.description or a.task_name)
            title.setText(title.fontMetrics().elidedText(a.task_name, Qt.TextElideMode.ElideRight, 165))
            t = W.label(rel_time(a.timestamp), muted=True)
            t.setStyleSheet("font-size:11px;")
            col.addWidget(title)
            col.addWidget(t)
            r.addLayout(col, 1)
            self.recent_list.addLayout(r)

    def _fill_upcoming(self) -> None:
        self._clear(self.up_list)
        rows = self.ctx.scheduler.upcoming(4)
        if not rows:
            self.up_list.addWidget(W.EmptyState("No scheduled tasks yet. Open the Scheduler to create one."))
            return
        for task, nxt in rows:
            r = QHBoxLayout()
            r.setSpacing(10)
            ic = QLabel()
            ic.setPixmap(icons.pixmap("clock", "#705D50", 18))
            r.addWidget(ic)
            name = W.label(task.name)
            name.setStyleSheet("font-weight:600;")
            r.addWidget(name, 2)
            r.addWidget(W.label(when_text(nxt), muted=True), 2)
            kind = {"once": "Once", "daily": "Daily", "weekly": "Weekly"}[task.schedule_type]
            r.addWidget(W.StatusBadge(kind, "warn"))
            sw = W.ToggleSwitch(task.enabled)
            sw.setToolTip(describe_schedule(task))
            sw.toggled.connect(lambda on, tid=task.id: self._toggle_task(tid, on))
            r.addWidget(sw)
            self.up_list.addLayout(r)

    def _toggle_task(self, task_id: int, on: bool) -> None:
        try:
            self.ctx.scheduler.set_enabled(task_id, on)
        except Exception as exc:
            W.show_error(self, "Scheduler", str(exc))
        self.refresh()

    def _fill_status(self) -> None:
        self._clear(self.status_lines)
        db_ok = self.ctx.db.check()
        sched = self.ctx.scheduler.is_running
        mon = self.ctx.monitor.is_running
        from ..ai.key_store import key_source
        ai = key_source() != "none"
        healthy = db_ok and sched
        self.status_icon.setPixmap(icons.pixmap("check-circle" if healthy else "alert-circle", "#5E7D58" if healthy else "#B5483B", 26))
        self.status_title.setText("All Systems Running Smoothly" if healthy else "Attention needed")
        lines = [
            ("Database", "connected" if db_ok else "unavailable"),
            ("Scheduler", "running" if sched else "stopped"),
            ("Folder monitor", f"watching {len(self.ctx.monitor.watched)} folder(s)" if mon else "stopped"),
            ("AI assistant (optional)", "configured" if ai else "not configured"),
        ]
        for name, value in lines:
            self.status_lines.addWidget(W.label(f"{name}: {value}", muted=True))
