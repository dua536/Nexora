"""Main window: sidebar navigation, top bar, page stack, status bar and notifications."""

from __future__ import annotations

from datetime import datetime, timedelta

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QCloseEvent, QIcon
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QStatusBar,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from ..config import APP_NAME, APP_VERSION, IMAGES_DIR
from ..context import AppContext
from . import icons
from . import widgets as W
from .ai_assistant import AIAssistantPage
from .automations import AutomationsPage
from .backup import BackupPage
from .dashboard import DashboardPage
from .history import HistoryPage
from .monitor import MonitorPage
from .organizer import OrganizerPage
from .renamer import RenamerPage
from .rules import RulesPage
from .scheduler import SchedulerPage
from .settings import SettingsPage
from .theme import apply_theme

NAV = [
    ("dashboard", "Dashboard", "dashboard"),
    ("automations", "Automations", "automations"),
    ("organizer", "File Organizer", "organizer"),
    ("renamer", "Bulk Renamer", "renamer"),
    ("rules", "Rule Builder", "rules"),
    ("monitor", "Folder Monitor", "monitor"),
    ("scheduler", "Scheduler", "scheduler"),
    ("backup", "Backup Manager", "backup"),
    ("history", "Activity History", "history"),
    ("ai", "AI Assistant", "ai"),
    ("settings", "Settings", "settings"),
]


class NavButton(QPushButton):
    def __init__(self, key: str, text: str, icon_name: str):
        super().__init__(text)
        self.key, self.icon_name = key, icon_name
        self.setObjectName("navButton")
        self.setCheckable(True)
        self.setAutoExclusive(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setIconSize(QSize(18, 18))
        self.setMinimumHeight(38)
        self._paint_icon(False)
        self.toggled.connect(self._paint_icon)

    def _paint_icon(self, checked: bool) -> None:
        self.setIcon(icons.icon(self.icon_name, "#FFFFFF" if checked else "#705D50", 18))


class MainWindow(QMainWindow):
    def __init__(self, ctx: AppContext):
        super().__init__()
        self.ctx = ctx
        self.setWindowTitle(f"{APP_NAME} - Intelligent Automation Suite")
        self.resize(1320, 840)
        self.setMinimumSize(1060, 700)
        logo = IMAGES_DIR / "autopilot.png"
        if logo.exists():
            self.setWindowIcon(QIcon(str(logo)))

        root = QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)
        outer = QHBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(self._build_sidebar())

        right = QVBoxLayout()
        right.setSpacing(0)
        right.addWidget(self._build_topbar())
        self.stack = QStackedWidget()
        self.stack.setObjectName("pages")
        right.addWidget(self.stack, 1)
        outer.addLayout(right, 1)

        self.pages = {
            "dashboard": DashboardPage(ctx), "automations": AutomationsPage(ctx), "organizer": OrganizerPage(ctx),
            "renamer": RenamerPage(ctx), "rules": RulesPage(ctx), "monitor": MonitorPage(ctx),
            "scheduler": SchedulerPage(ctx), "backup": BackupPage(ctx), "history": HistoryPage(ctx),
            "ai": AIAssistantPage(ctx), "settings": SettingsPage(ctx),
        }
        for page in self.pages.values():
            page.navigate_cb = self.navigate
            self.stack.addWidget(page)

        self._build_status_bar()
        self.tray: QSystemTrayIcon | None = None
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray = QSystemTrayIcon(self.windowIcon(), self)
            self.tray.show()

        ctx.bus.data_changed.connect(self._on_data_changed)
        ctx.bus.notify.connect(self._on_notify)
        ctx.bus.theme_changed.connect(self._apply_theme)
        self.settings_page().theme_applied = self._apply_theme
        self._apply_theme()
        self.navigate("dashboard")
        for note in ctx.startup_notes:
            self.statusBar().showMessage(note, 8000)

    # -- construction ---------------------------------------------------------
    def _build_sidebar(self) -> QFrame:
        side = QFrame()
        side.setObjectName("sidebar")
        side.setFixedWidth(224)
        lay = QVBoxLayout(side)
        lay.setContentsMargins(14, 18, 14, 14)
        lay.setSpacing(3)
        logo = QLabel()
        logo.setPixmap(icons.image_pixmap("logo", 46))
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(logo)
        name = W.label(APP_NAME, "brandName")
        name.setAlignment(Qt.AlignmentFlag.AlignCenter)
        tag = W.label("Automate. Organize. Optimize.", "brandTag")
        tag.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(name)
        lay.addWidget(tag)
        lay.addSpacing(14)
        self.nav_buttons: dict[str, NavButton] = {}
        for key, text, ic in NAV:
            b = NavButton(key, text, ic)
            b.clicked.connect(lambda _=False, k=key: self.navigate(k))
            self.nav_buttons[key] = b
            lay.addWidget(b)
        lay.addStretch()
        card = QFrame()
        card.setObjectName("sideStatus")
        cl = QVBoxLayout(card)
        cl.setContentsMargins(12, 10, 12, 10)
        cl.setSpacing(2)
        cl.addWidget(W.label("Works offline", "sectionTitle"))
        cl.addWidget(W.label("Everything runs on this computer. Only the optional AI Assistant needs internet.", muted=True, wrap=True))
        lay.addWidget(card)
        return side

    def _build_topbar(self) -> QWidget:
        bar = QWidget()
        bar.setObjectName("root")
        row = QHBoxLayout(bar)
        row.setContentsMargins(30, 14, 30, 4)
        row.addStretch()
        self.search = QLineEdit()
        self.search.setObjectName("globalSearch")
        self.search.setPlaceholderText("Search pages, rules, activity…")
        self.search.addAction(icons.icon("search", "#857B72", 16), QLineEdit.ActionPosition.LeadingPosition)
        self.search.returnPressed.connect(self._global_search)
        row.addWidget(self.search)
        self.bell = W.make_button(variant="tool", tooltip="Recent errors")
        self.bell.setObjectName("iconButton")
        self.bell.setIcon(icons.icon("bell", "#705D50", 20))
        self.bell.setIconSize(QSize(20, 20))
        self.bell.setFixedSize(36, 36)
        self.bell.clicked.connect(self._open_errors)
        self.badge = QLabel("0", self.bell)
        self.badge.setObjectName("badgeDot")
        self.badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.badge.setFixedSize(16, 16)
        self.badge.move(20, 2)
        self.badge.hide()
        row.addWidget(self.bell)
        self.avatar = QLabel("U")
        self.avatar.setObjectName("avatar")
        self.avatar.setFixedSize(32, 32)
        self.avatar.setAlignment(Qt.AlignmentFlag.AlignCenter)
        row.addWidget(self.avatar)
        return bar

    def _build_status_bar(self) -> None:
        sb = QStatusBar()
        self.setStatusBar(sb)
        self.status_dot = QLabel("●  Ready")
        sb.addWidget(self.status_dot)
        sb.addPermanentWidget(QLabel(f"Version {APP_VERSION}  ·  {APP_NAME}"))

    # -- behaviour -----------------------------------------------------------------
    def settings_page(self) -> SettingsPage:
        return self.pages["settings"]  # type: ignore[return-value]

    def navigate(self, key: str) -> None:
        page = self.pages[key]
        self.nav_buttons[key].setChecked(True)
        self.stack.setCurrentWidget(page)
        page.refresh()
        self._update_chrome()

    def current_key(self) -> str:
        return next(k for k, p in self.pages.items() if p is self.stack.currentWidget())

    def _update_chrome(self) -> None:
        name = self.ctx.repos.settings.get("username") or "User"
        self.avatar.setText(name[:1].upper())
        self.avatar.setToolTip(name)
        since = datetime.now() - timedelta(hours=24)
        errors = self.ctx.repos.activity.count_since(since, "error")
        self.badge.setText(str(min(errors, 99)))
        self.badge.setVisible(errors > 0)
        busy = self.ctx.tasks.pending()
        self.status_dot.setText("●  Working…" if busy else ("●  Monitoring" if self.ctx.monitor.is_running else "●  Ready"))

    def _on_data_changed(self, kind: str) -> None:
        self._update_chrome()
        page = self.stack.currentWidget()
        page.on_data_changed(kind)

    def _on_notify(self, title: str, message: str, kind: str) -> None:
        self.statusBar().showMessage(f"{title}: {message}", 6000)
        if self.tray and self.ctx.repos.settings.get_bool("notifications"):
            icon = QSystemTrayIcon.MessageIcon.Critical if kind == "error" else QSystemTrayIcon.MessageIcon.Information
            self.tray.showMessage(title, message, icon, 5000)

    def _apply_theme(self) -> None:
        s = self.ctx.repos.settings
        apply_theme(QApplication.instance(), s.get("theme"), s.get("font_size"))

    def _open_errors(self) -> None:
        self.navigate("history")
        self.pages["history"].set_filters(status="error")  # type: ignore[attr-defined]

    def _global_search(self) -> None:
        text = self.search.text().strip()
        if not text:
            return
        low = text.lower()
        for key, title, _ in NAV:
            if low in title.lower():
                self.navigate(key)
                self.search.clear()
                return
        if self.ctx.repos.rules.list(search=text):
            self.navigate("automations")
            self.pages["automations"].set_search(text)  # type: ignore[attr-defined]
        else:
            self.navigate("history")
            self.pages["history"].set_filters(search=text)  # type: ignore[attr-defined]
        self.search.clear()

    def closeEvent(self, event: QCloseEvent) -> None:
        if self.ctx.tasks.pending():
            if not W.confirm(self, "Work in progress", "Background work is still running. Quit anyway?",
                             "Running tasks will be asked to stop. Files that are already moved stay moved (see Activity History → Undo).",
                             "Quit"):
                event.ignore()
                return
        self.ctx.shutdown()
        event.accept()
