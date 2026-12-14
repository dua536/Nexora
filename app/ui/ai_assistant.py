"""AI Assistant page: natural language -> reviewable, editable, validated rule (Groq, optional)."""

from __future__ import annotations

import json

from PySide6.QtCore import Slot
from PySide6.QtWidgets import QHBoxLayout, QPlainTextEdit

from ..ai.ai_assistant import MAX_REQUEST_CHARS, AIRuleAssistant
from ..ai.key_store import key_source
from ..ai.response_parser import RuleParseError, parse_rule_response
from ..workers.file_worker import QtJob
from . import widgets as W
from .base_page import BasePage

EXAMPLES = [
    ("organizer", "Move PDFs to Documents", "Move all PDF files from Downloads to Documents/PDFs"),
    ("renamer", "Date-stamp image names", "Add today's date to every image file name"),
    ("backup", "Copy big files", "Copy files larger than 100 MB to a folder called Big Files"),
]


class AIAssistantPage(BasePage):
    key = "ai"
    title = "AI Assistant"
    subtitle = "Describe what you want to automate in plain language. You review and approve every rule."
    illustration = "robot"

    def __init__(self, ctx):
        super().__init__(ctx)
        self._job: QtJob | None = None
        self._spec = None

        self.notice = W.Card(name="noticeBox", with_shadow=False, margins=(14, 10, 14, 10))
        row = QHBoxLayout()
        self.notice_text = W.label("", wrap=True)
        row.addWidget(self.notice_text, 1)
        goto = W.make_button("Open Settings", "soft")
        goto.clicked.connect(lambda: self.navigate_cb and self.navigate_cb("settings"))
        row.addWidget(goto)
        self.notice.box.addLayout(row)
        self.body.addWidget(self.notice)

        card = W.Card()
        card.add_title("How can I help you automate your tasks?", "ai")
        self.prompt = QPlainTextEdit()
        self.prompt.setPlaceholderText("e.g. Move all PDF files from Downloads to Documents/PDFs")
        self.prompt.setFixedHeight(88)
        card.box.addWidget(self.prompt)
        self.counter = W.label("", muted=True)
        row = QHBoxLayout()
        row.addWidget(self.counter)
        row.addStretch()
        self.gen = W.make_button("Generate Rule", "primary", "ai")
        self.gen.clicked.connect(self.generate)
        row.addWidget(self.gen)
        card.box.addLayout(row)
        card.box.addWidget(W.label("Example requests", muted=True))
        ex = QHBoxLayout()
        for ic, short, text in EXAMPLES:
            b = W.make_button(short, "chip", ic)
            b.setToolTip(text)
            b.clicked.connect(lambda _=False, t=text: self.prompt.setPlainText(t))
            ex.addWidget(b)
        card.box.addLayout(ex)
        card.box.addWidget(W.label("Privacy: only the sentence you type is sent to Groq. File names and file contents are never sent. The AI cannot run code or touch your files.", muted=True, wrap=True))
        self.body.addWidget(card)
        self.prompt.textChanged.connect(self._count)

        self.error = W.Card(name="errorBox", with_shadow=False, margins=(14, 10, 14, 10))
        self.error_text = W.label("", wrap=True)
        self.error.box.addWidget(self.error_text)
        self.error.hide()
        self.body.addWidget(self.error)

        self.result = W.Card()
        self.result.add_title("Suggested rule", "check-circle")
        self.summary = W.label("", wrap=True)
        self.result.box.addWidget(self.summary)
        self.result.box.addWidget(W.label("Review or edit the JSON below. It is validated again when you save.", muted=True))
        self.editor = QPlainTextEdit()
        self.editor.setObjectName("codeView")
        self.editor.setMinimumHeight(190)
        self.result.box.addWidget(self.editor)
        self.save_error = W.label("", wrap=True)
        self.save_error.setStyleSheet("color:#A5483B;")
        self.result.box.addWidget(self.save_error)
        btns = QHBoxLayout()
        btns.addStretch()
        discard = W.make_button("Discard")
        discard.clicked.connect(self.discard)
        edit = W.make_button("Edit in Rule Builder", "soft", "edit")
        edit.clicked.connect(self.edit_in_builder)
        self.save_btn = W.make_button("Save This Rule", "primary", "check")
        self.save_btn.clicked.connect(self.save)
        for b in (discard, edit, self.save_btn):
            btns.addWidget(b)
        self.result.box.addLayout(btns)
        self.result.hide()
        self.body.addWidget(self.result)
        self.body.addStretch()
        self._count()

    def refresh(self) -> None:
        src = key_source()
        if src == "none":
            self.notice_text.setText("The AI Assistant is optional and needs a free Groq API key. Everything else in NEXORA works without it.")
            self.notice.show()
        else:
            self.notice.hide()

    def _count(self) -> None:
        n = len(self.prompt.toPlainText())
        self.counter.setText(f"{n}/{MAX_REQUEST_CHARS}")

    # -- generate ----------------------------------------------------------------------
    def generate(self) -> None:
        request = self.prompt.toPlainText().strip()
        self.error.hide()
        if not request:
            self._show_error("Please describe what you want to automate first.")
            return
        self.gen.setEnabled(False)
        self.gen.setText("Thinking…")
        assistant = AIRuleAssistant(self.ctx.groq_client())
        self._job = QtJob(self.ctx.tasks, "ai", lambda t, p: assistant.suggest_rule(request))
        self._job.finished.connect(self._generated)
        self._job.failed.connect(self._gen_failed)
        self._job.start()

    def _reset_button(self) -> None:
        self.gen.setEnabled(True)
        self.gen.setText("Generate Rule")

    @Slot(object)
    def _generated(self, suggestion) -> None:
        self._reset_button()
        self.show_suggestion(suggestion.spec)

    def show_suggestion(self, spec) -> None:
        self._spec = spec
        self.summary.setText(spec.summary())
        self.editor.setPlainText(json.dumps(spec.to_dict(), indent=2, ensure_ascii=False))
        self.save_error.setText("")
        self.result.show()

    @Slot(str)
    def _gen_failed(self, message: str) -> None:
        self._reset_button()
        self._show_error(message)

    def _show_error(self, message: str) -> None:
        self.error_text.setText("⚠ " + message)
        self.error.show()

    # -- review -------------------------------------------------------------------------
    def _parse_editor(self):
        try:
            return parse_rule_response(self.editor.toPlainText(), default_name="AI suggested rule")
        except RuleParseError as exc:
            self.save_error.setText(str(exc))
            return None

    def save(self) -> bool:
        spec = self._parse_editor()
        if spec is None:
            return False
        self.save_error.setText("")
        created = self.ctx.repos.rules.create(spec, origin="ai")
        self.ctx.repos.activity.add(f"AI rule saved: {spec.name}", "success", spec.summary(), source="manual", rule_id=created.id)
        W.show_info(self, "Rule saved", f"“{spec.name}” was saved. You can enable, edit or run it from Automations.")
        self.discard()
        return True

    def edit_in_builder(self) -> None:
        spec = self._parse_editor()
        if spec is None:
            return
        if self.navigate_cb:
            self.navigate_cb("rules")
        self.window().pages["rules"].load_spec(spec, None, "ai")  # type: ignore[attr-defined]

    def discard(self) -> None:
        self.result.hide()
        self._spec = None
        self.save_error.setText("")
