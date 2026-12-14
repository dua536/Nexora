"""Reusable, themed widgets and dialog helpers."""

from __future__ import annotations

from PySide6.QtCore import QPoint, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (
    QAbstractButton,
    QFileDialog,
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from . import icons

PRIMARY = "#705D50"
MUTED = "#857B72"


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def repolish(widget: QWidget) -> None:
    widget.style().unpolish(widget)
    widget.style().polish(widget)
    widget.update()


def make_button(text: str = "", variant: str | None = None, icon_name: str | None = None, tooltip: str = "") -> QPushButton:
    btn = QPushButton(text)
    if variant:
        btn.setProperty("variant", variant)
    if icon_name:
        color = "#FFFFFF" if variant == "primary" else ("#A5483B" if variant == "danger" else PRIMARY)
        btn.setIcon(icons.icon(icon_name, color, 18))
        btn.setIconSize(QSize(16, 16))
    if tooltip:
        btn.setToolTip(tooltip)
    btn.setCursor(Qt.CursorShape.PointingHandCursor)
    return btn


def tool_button(icon_name: str, tooltip: str, color: str = PRIMARY) -> QPushButton:
    btn = make_button(variant="tool", tooltip=tooltip)
    btn.setIcon(icons.icon(icon_name, color, 18))
    btn.setIconSize(QSize(17, 17))
    btn.setFixedSize(32, 32)
    return btn


def shadow(widget: QWidget, blur: int = 26, dy: int = 5, alpha: int = 22) -> None:
    effect = QGraphicsDropShadowEffect(widget)
    effect.setBlurRadius(blur)
    effect.setOffset(0, dy)
    effect.setColor(QColor(90, 70, 50, alpha))
    widget.setGraphicsEffect(effect)


def label(text: str = "", name: str | None = None, muted: bool = False, wrap: bool = False) -> QLabel:
    lab = QLabel(text)
    if name:
        lab.setObjectName(name)
    if muted:
        lab.setProperty("muted", True)
    lab.setWordWrap(wrap)
    return lab


class Card(QFrame):
    def __init__(self, parent: QWidget | None = None, name: str = "card", with_shadow: bool = True, margins=(18, 16, 18, 16), spacing: int = 10):
        super().__init__(parent)
        self.setObjectName(name)
        self.box = QVBoxLayout(self)
        self.box.setContentsMargins(*margins)
        self.box.setSpacing(spacing)
        if with_shadow:
            shadow(self)

    def add_title(self, text: str, icon_name: str | None = None, right: QWidget | None = None) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(8)
        if icon_name:
            ic = QLabel()
            ic.setPixmap(icons.pixmap(icon_name, PRIMARY, 18))
            row.addWidget(ic)
        row.addWidget(label(text, "sectionTitle"))
        row.addStretch()
        if right is not None:
            row.addWidget(right)
        self.box.addLayout(row)
        return row


class StatusBadge(QLabel):
    def __init__(self, text: str = "", kind: str = "neutral", parent: QWidget | None = None):
        super().__init__(text, parent)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        self.set(text, kind)

    def set(self, text: str, kind: str) -> None:
        self.setText(text)
        self.setProperty("badge", kind)
        repolish(self)


STATUS_KIND = {"success": "success", "error": "error", "warning": "warn", "info": "info", "cancelled": "warn",
               "running": "info", "done": "success", "undone": "neutral", "failed": "error"}


def status_badge(status: str | None, text: str | None = None) -> StatusBadge:
    kind = STATUS_KIND.get(status or "", "neutral")
    return StatusBadge(text or (status or "Never run").capitalize(), kind)


class ToggleSwitch(QAbstractButton):
    """iOS-style switch."""

    def __init__(self, checked: bool = False, parent: QWidget | None = None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setChecked(checked)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(42, 24)

    def sizeHint(self) -> QSize:
        return QSize(42, 24)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        on = self.isChecked()
        enabled = self.isEnabled()
        track = QColor(PRIMARY if on else "#D9D0C6")
        if not enabled:
            track.setAlpha(120)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(track)
        p.drawRoundedRect(self.rect().adjusted(1, 2, -1, -2), 10, 10)
        d = 18
        x = self.width() - d - 4 if on else 4
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(QPoint(x + d // 2, self.height() // 2), d // 2, d // 2)
        p.end()


class PageHeader(QWidget):
    def __init__(self, title: str, subtitle: str, illustration: str | None = None, parent: QWidget | None = None):
        super().__init__(parent)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        col = QVBoxLayout()
        col.setSpacing(2)
        self.title = label(title, "pageTitle")
        self.subtitle = label(subtitle, "pageSubtitle", wrap=True)
        col.addWidget(self.title)
        col.addWidget(self.subtitle)
        row.addLayout(col, 1)
        self.actions = QHBoxLayout()
        self.actions.setSpacing(8)
        row.addLayout(self.actions)
        if illustration:
            img = QLabel()
            img.setPixmap(icons.image_pixmap(illustration, 78))
            row.addWidget(img)


class FolderPicker(QWidget):
    changed = Signal(str)

    def __init__(self, placeholder: str = "Choose a folder…", parent: QWidget | None = None):
        super().__init__(parent)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        self.edit = QLineEdit()
        self.edit.setPlaceholderText(placeholder)
        self.button = make_button("Browse", "primary")
        self.button.setCursor(Qt.CursorShape.PointingHandCursor)
        row.addWidget(self.edit, 1)
        row.addWidget(self.button)
        self.button.clicked.connect(self._browse)
        self.edit.textChanged.connect(self.changed)

    def _browse(self) -> None:
        start = self.edit.text().strip() or ""
        chosen = QFileDialog.getExistingDirectory(self, "Select folder", start)
        if chosen:
            self.edit.setText(chosen)

    def text(self) -> str:
        return self.edit.text().strip()

    def setText(self, value: str) -> None:
        self.edit.setText(value)


def scroll_wrap(widget: QWidget) -> QScrollArea:
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.Shape.NoFrame)
    area.setWidget(widget)
    return area


def make_table(headers: list[str], stretch_col: int | None = None, row_height: int = 40) -> QTableWidget:
    t = QTableWidget(0, len(headers))
    t.setHorizontalHeaderLabels(headers)
    t.verticalHeader().setVisible(False)
    t.verticalHeader().setDefaultSectionSize(row_height)
    t.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
    t.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
    t.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
    t.setShowGrid(False)
    t.setAlternatingRowColors(False)
    t.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    t.setHorizontalScrollMode(QTableWidget.ScrollMode.ScrollPerPixel)
    t.setVerticalScrollMode(QTableWidget.ScrollMode.ScrollPerPixel)
    t.horizontalHeader().setHighlightSections(False)
    t.horizontalHeader().setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    t.horizontalHeader().setStretchLastSection(stretch_col is None)
    if stretch_col is not None:
        from PySide6.QtWidgets import QHeaderView
        t.horizontalHeader().setSectionResizeMode(stretch_col, QHeaderView.ResizeMode.Stretch)
    return t


def item(text: str, tooltip: str | None = None, align_center: bool = False) -> QTableWidgetItem:
    it = QTableWidgetItem(text)
    it.setToolTip(tooltip if tooltip is not None else text)
    if align_center:
        it.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
    return it


def cell_widget(inner: QWidget, align=Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft) -> QWidget:
    holder = QWidget()
    lay = QHBoxLayout(holder)
    lay.setContentsMargins(8, 0, 8, 0)
    lay.addWidget(inner, 0, align)
    return holder


def h_line() -> QFrame:
    line = QFrame()
    line.setObjectName("line")
    line.setFrameShape(QFrame.Shape.HLine)
    return line


class EmptyState(QLabel):
    def __init__(self, text: str, parent: QWidget | None = None):
        super().__init__(text, parent)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setProperty("muted", True)
        self.setWordWrap(True)
        self.setMinimumHeight(60)


# ---------------------------------------------------------------------------
# dialogs (kept in one place so tests can patch them)
# ---------------------------------------------------------------------------
def _box(parent, kind, title, text, detail="") -> QMessageBox:
    box = QMessageBox(parent)
    box.setIcon(kind)
    box.setWindowTitle(title)
    box.setText(text)
    if detail:
        box.setDetailedText(detail)
    return box


def confirm(parent, title: str, text: str, detail: str = "", ok_text: str = "Confirm") -> bool:
    box = _box(parent, QMessageBox.Icon.Question, title, text, detail)
    ok = box.addButton(ok_text, QMessageBox.ButtonRole.AcceptRole)
    box.addButton("Cancel", QMessageBox.ButtonRole.RejectRole)
    box.setDefaultButton(ok)
    box.exec()
    return box.clickedButton() is ok


def show_error(parent, title: str, text: str, detail: str = "") -> None:
    _box(parent, QMessageBox.Icon.Warning, title, text, detail).exec()


def show_info(parent, title: str, text: str, detail: str = "") -> None:
    _box(parent, QMessageBox.Icon.Information, title, text, detail).exec()
