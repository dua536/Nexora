"""Common scaffolding for every page: scrollable body + header."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QScrollArea, QVBoxLayout, QWidget

from ..context import AppContext
from .widgets import PageHeader


class BasePage(QWidget):
    key = ""
    title = ""
    subtitle = ""
    illustration: str | None = None
    navigate_cb = None  # set by the main window: callable(page_key)

    def __init__(self, ctx: AppContext, parent: QWidget | None = None):
        super().__init__(parent)
        self.ctx = ctx
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        outer.addWidget(self._scroll)
        host = QWidget()
        host.setObjectName("pageHost")
        self._scroll.setWidget(host)
        self.body = QVBoxLayout(host)
        self.body.setContentsMargins(26, 20, 26, 20)
        self.body.setSpacing(16)
        self.header = PageHeader(self.title, self.subtitle, self.illustration)
        self.body.addWidget(self.header)

    def refresh(self) -> None:
        """Reload data from the database. Called whenever the page becomes visible."""

    def on_data_changed(self, kind: str) -> None:
        """Called (GUI thread) when any repository changed. Pages override when interested."""
