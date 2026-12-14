"""Settings: preferences, default folders, appearance, notifications, Groq configuration, data locations."""

from __future__ import annotations

from PySide6.QtCore import QUrl, Slot
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLineEdit, QSpinBox, QWidget

from ..ai.key_store import SecretStorageError, delete_api_key, key_source, save_api_key
from ..config import DEFAULT_GROQ_MODEL
from ..workers.file_worker import QtJob
from . import widgets as W
from .base_page import BasePage
from .theme import FONT_SIZES, THEMES

SUGGESTED_MODELS = [DEFAULT_GROQ_MODEL, "llama-3.1-8b-instant"]


def _row(label_text: str, widget: QWidget, hint: str = "") -> QHBoxLayout:
    row = QHBoxLayout()
    col = W.label(label_text)
    col.setMinimumWidth(190)
    row.addWidget(col)
    row.addWidget(widget, 1)
    if hint:
        widget.setToolTip(hint)
    return row


class SettingsPage(BasePage):
    key = "settings"
    title = "Settings"
    subtitle = "Manage application preferences."
    theme_applied = None  # callback installed by the main window

    def __init__(self, ctx):
        super().__init__(ctx)
        self._job: QtJob | None = None

        gen = W.Card()
        gen.add_title("Appearance & general", "settings")
        self.username = QLineEdit()
        self.theme = QComboBox()
        self.theme.addItems(list(THEMES))
        self.font = QComboBox()
        self.font.addItems(list(FONT_SIZES))
        self.notify = W.ToggleSwitch()
        self.notify.setToolTip("Show a desktop notification when tasks finish or fail")
        gen.box.addLayout(_row("Your name", self.username))
        gen.box.addLayout(_row("Theme", self.theme))
        gen.box.addLayout(_row("Text size", self.font))
        nrow = QHBoxLayout()
        nrow.addWidget(W.label("Notifications"))
        nrow.addStretch()
        nrow.addWidget(W.label("Get notified when tasks complete or errors occur", muted=True))
        nrow.addWidget(self.notify)
        gen.box.addLayout(nrow)
        self.stable = QSpinBox()
        self.stable.setRange(1, 60)
        self.stable.setSuffix(" s")
        gen.box.addLayout(_row("Folder monitor: wait for stable files", self.stable, "How long a new file must stop changing before it is processed"))
        self.body.addWidget(gen)

        fol = W.Card()
        fol.add_title("Default folders", "organizer")
        self.org_folder = W.FolderPicker("Default folder for the File Organizer")
        self.bk_dest = W.FolderPicker("Default backup destination")
        self.dest_base = W.FolderPicker("Base for relative rule destinations (default: your home folder)")
        fol.box.addLayout(_row("File Organizer", self.org_folder))
        fol.box.addLayout(_row("Backup destination", self.bk_dest))
        fol.box.addLayout(_row("Rule destination base", self.dest_base))
        self.body.addWidget(fol)

        ai = W.Card()
        self.ai_badge = W.StatusBadge("Not configured", "neutral")
        ai.add_title("AI Assistant (Groq) — optional", "ai", self.ai_badge)
        self.key = QLineEdit()
        self.key.setEchoMode(QLineEdit.EchoMode.Password)
        self.key.setPlaceholderText("Paste your Groq API key (gsk_…)")
        krow = QHBoxLayout()
        krow.addWidget(self.key, 1)
        sk = W.make_button("Save key", "primary")
        sk.clicked.connect(self.save_key)
        rk = W.make_button("Remove", "danger")
        rk.clicked.connect(self.remove_key)
        krow.addWidget(sk)
        krow.addWidget(rk)
        kc = QHBoxLayout()
        kc.addWidget(W.label("API key"))
        kc.itemAt(0).widget().setMinimumWidth(190)
        kc.addLayout(krow, 1)
        ai.box.addLayout(kc)
        self.key_info = W.label("", muted=True, wrap=True)
        ai.box.addWidget(self.key_info)
        self.model = QComboBox()
        self.model.setEditable(True)
        self.model.addItems(SUGGESTED_MODELS)
        ai.box.addLayout(_row("Model", self.model, "Any model id available to your Groq account"))
        self.timeout = QSpinBox()
        self.timeout.setRange(5, 120)
        self.timeout.setSuffix(" s")
        ai.box.addLayout(_row("Request timeout", self.timeout))
        trow = QHBoxLayout()
        self.test_btn = W.make_button("Test connection", "soft", "refresh")
        self.test_btn.clicked.connect(self.test_connection)
        self.test_result = W.label("", wrap=True)
        trow.addWidget(self.test_btn)
        trow.addWidget(self.test_result, 1)
        ai.box.addLayout(trow)
        self.body.addWidget(ai)

        data = W.Card()
        data.add_title("Data & logs", "database")
        self.db_label = W.label("", wrap=True)
        self.log_label = W.label("", wrap=True)
        self.db_label.setTextInteractionFlags(self.db_label.textInteractionFlags() | self.db_label.textInteractionFlags().TextSelectableByMouse)
        drow = QHBoxLayout()
        drow.addWidget(self.db_label, 1)
        o1 = W.make_button("Open folder", "soft", "folder-open")
        o1.clicked.connect(lambda: self._open(self.ctx.paths.data_dir))
        drow.addWidget(o1)
        lrow = QHBoxLayout()
        lrow.addWidget(self.log_label, 1)
        o2 = W.make_button("Open logs", "soft", "folder-open")
        o2.clicked.connect(lambda: self._open(self.ctx.paths.log_dir))
        lrow.addWidget(o2)
        data.box.addLayout(drow)
        data.box.addLayout(lrow)
        self.body.addWidget(data)

        bar = QHBoxLayout()
        bar.addStretch()
        self.saved = W.label("", muted=True)
        bar.addWidget(self.saved)
        reset = W.make_button("Reset changes")
        reset.clicked.connect(self.refresh)
        save = W.make_button("Save Settings", "primary", "check")
        save.clicked.connect(self.save)
        bar.addWidget(reset)
        bar.addWidget(save)
        self.body.addLayout(bar)
        self.body.addStretch()

    # -- load / save -------------------------------------------------------------------
    def refresh(self) -> None:
        s = self.ctx.repos.settings
        self.username.setText(s.get("username"))
        self.theme.setCurrentText(s.get("theme") if s.get("theme") in THEMES else "Light (Warm)")
        self.font.setCurrentText(s.get("font_size"))
        self.notify.setChecked(s.get_bool("notifications"))
        self.stable.setValue(max(1, s.get_int("stable_seconds", 2)))
        self.org_folder.setText(s.get("organizer_folder"))
        self.bk_dest.setText(s.get("backup_destination"))
        self.dest_base.setText(s.get("destination_base"))
        self.model.setCurrentText(self.ctx.groq_model())
        self.timeout.setValue(max(5, s.get_int("groq_timeout", 30)))
        self.db_label.setText(f"Database: {self.ctx.paths.db_file}")
        self.log_label.setText(f"Log file: {self.ctx.paths.log_file}")
        self._key_status()
        self.saved.setText("")

    def save(self) -> None:
        s = self.ctx.repos.settings
        for key, value in {
            "username": self.username.text().strip() or "User", "theme": self.theme.currentText(),
            "font_size": self.font.currentText(), "notifications": self.notify.isChecked(),
            "stable_seconds": self.stable.value(), "organizer_folder": self.org_folder.text(),
            "backup_destination": self.bk_dest.text(), "destination_base": self.dest_base.text(),
            "groq_model": self.model.currentText().strip(), "groq_timeout": self.timeout.value(),
        }.items():
            s.set(key, value)
        self.ctx.bus.theme_changed.emit()
        self.saved.setText("Settings saved ✓")

    def _open(self, path) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    # -- Groq ---------------------------------------------------------------------------------
    def _key_status(self, tested: bool | None = None) -> None:
        src = key_source()
        texts = {"keyring": "A key is stored in the secure credential store of your operating system.",
                 "environment": "Using the GROQ_API_KEY environment variable / .env file.",
                 "none": "No key configured. AI features are disabled; everything else works."}
        self.key_info.setText(texts[src])
        if tested is True:
            self.ai_badge.set("Connected", "success")
        elif tested is False:
            self.ai_badge.set("Connection failed", "error")
        else:
            self.ai_badge.set("Key saved" if src != "none" else "Not configured", "info" if src != "none" else "neutral")

    def save_key(self) -> None:
        try:
            save_api_key(self.key.text())
        except SecretStorageError as exc:
            W.show_error(self, "API key", str(exc))
            return
        self.key.clear()
        self._key_status()
        self.test_result.setText("Key saved securely. Press “Test connection” to check it.")

    def remove_key(self) -> None:
        if not W.confirm(self, "Remove API key", "Remove the stored Groq API key from this computer?", ok_text="Remove"):
            return
        try:
            delete_api_key()
        except SecretStorageError as exc:
            W.show_error(self, "API key", str(exc))
        self._key_status()
        self.test_result.setText("")

    def test_connection(self) -> None:
        self.ctx.repos.settings.set("groq_timeout", self.timeout.value())
        client = self.ctx.groq_client()
        self.test_btn.setEnabled(False)
        self.test_result.setText("Testing…")
        self._job = QtJob(self.ctx.tasks, "groq-test", lambda t, p: client.test_connection())
        self._job.finished.connect(self._test_ok)
        self._job.failed.connect(self._test_failed)
        self._job.start()

    @Slot(object)
    def _test_ok(self, models) -> None:
        self.test_btn.setEnabled(True)
        current = self.model.currentText()
        self.model.clear()
        self.model.addItems(models)
        self.model.setCurrentText(current)
        self.test_result.setText(f"✓ Connected. {len(models)} models available. Selected: {current}")
        self._key_status(True)

    @Slot(str)
    def _test_failed(self, message: str) -> None:
        self.test_btn.setEnabled(True)
        self.test_result.setText("✗ " + message)
        self._key_status(False)
