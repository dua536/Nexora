"""Rule Builder: create, edit, test and manage automation rules."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QComboBox, QHBoxLayout, QLabel, QLineEdit, QVBoxLayout, QWidget

from ..core.rule_validator import ACTION_TYPES, CONDITION_FIELDS, TRIGGER_LABELS, RuleSpec, validate_rule
from ..database.models import Rule
from ..services.file_service import PathSafetyError
from . import widgets as W
from .base_page import BasePage

PLACEHOLDERS = {
    "extension": ".pdf, .docx", "name_contains": "invoice", "name_starts_with": "IMG_", "name_ends_with": "_final",
    "size_greater_mb": "10", "size_less_mb": "1", "older_than_days": "30",
}


class ConditionRow(QWidget):
    def __init__(self, on_remove, field: str = "extension", value: str = ""):
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        self.field = QComboBox()
        for key, label in CONDITION_FIELDS.items():
            self.field.addItem(label, key)
        self.field.setCurrentIndex(self.field.findData(field))
        self.value = QLineEdit(value)
        self.field.currentIndexChanged.connect(self._placeholder)
        self._placeholder()
        rm = W.tool_button("x", "Remove condition")
        rm.clicked.connect(lambda: on_remove(self))
        row.addWidget(self.field, 2)
        row.addWidget(self.value, 2)
        row.addWidget(rm)

    def _placeholder(self) -> None:
        self.value.setPlaceholderText(PLACEHOLDERS.get(self.field.currentData(), ""))

    def data(self) -> dict:
        return {"field": self.field.currentData(), "value": self.value.text().strip()}


class RulesPage(BasePage):
    key = "rules"
    title = "Rule Builder"
    subtitle = "Create smart automation rules: when something happens, check conditions, then act."
    illustration = "docgear"

    def __init__(self, ctx):
        super().__init__(ctx)
        self.editing_id: int | None = None
        self.origin = "manual"
        self.cond_rows: list[ConditionRow] = []
        cols = QHBoxLayout()
        cols.setSpacing(14)
        self.body.addLayout(cols)

        # ----- editor ---------------------------------------------------------
        editor = W.Card()
        self.mode_label = W.label("New rule", muted=True)
        editor.add_title("Rule Details", "rules", self.mode_label)
        self.name = QLineEdit()
        self.name.setPlaceholderText("Rule name, e.g. Organize PDF Files")
        self.desc = QLineEdit()
        self.desc.setPlaceholderText("Description (optional), e.g. Move PDFs from Downloads to Documents/PDFs")
        editor.box.addWidget(self.name)
        editor.box.addWidget(self.desc)
        editor.box.addWidget(W.h_line())
        editor.box.addWidget(W.label("Rule Logic", "sectionTitle"))

        editor.box.addLayout(self._step(1, "Trigger", "When should this rule run?"))
        self.trigger = QComboBox()
        for k, v in TRIGGER_LABELS.items():
            self.trigger.addItem(v, k)
        editor.box.addWidget(self.trigger)
        self.source = W.FolderPicker("Folder this rule applies to (optional for monitored folders)")
        editor.box.addWidget(self.source)

        editor.box.addLayout(self._step(2, "Conditions", "All conditions must match. Leave empty to match every file."))
        self.cond_box = QVBoxLayout()
        self.cond_box.setSpacing(6)
        editor.box.addLayout(self.cond_box)
        add = W.make_button("Add condition", "soft", "plus")
        add.clicked.connect(lambda: self.add_condition())
        editor.box.addWidget(add, 0, Qt.AlignmentFlag.AlignLeft)

        editor.box.addLayout(self._step(3, "Action", "What should happen to matching files?"))
        self.action = QComboBox()
        for k, v in ACTION_TYPES.items():
            self.action.addItem(v, k)
        self.action.currentIndexChanged.connect(self._action_changed)
        editor.box.addWidget(self.action)
        self.dest = W.FolderPicker("Destination, e.g. Documents/PDFs (relative to your home folder) or a full path")
        editor.box.addWidget(self.dest)
        self.rename_box = QWidget()
        rb = QVBoxLayout(self.rename_box)
        rb.setContentsMargins(0, 0, 0, 0)
        r1 = QHBoxLayout()
        self.prefix, self.suffix = QLineEdit(), QLineEdit()
        self.prefix.setPlaceholderText("Prefix")
        self.suffix.setPlaceholderText("Suffix")
        r1.addWidget(self.prefix)
        r1.addWidget(self.suffix)
        rb.addLayout(r1)
        r2 = QHBoxLayout()
        self.add_date = QCheckBox("Add date")
        self.date_fmt = QLineEdit("YYYY-MM-DD")
        r2.addWidget(self.add_date)
        r2.addWidget(self.date_fmt)
        rb.addLayout(r2)
        editor.box.addWidget(self.rename_box)
        crow = QHBoxLayout()
        crow.addWidget(W.label("If the name already exists:", muted=True))
        self.conflict = QComboBox()
        self.conflict.addItem("Keep both (add a number)", "rename")
        self.conflict.addItem("Skip the file", "skip")
        crow.addWidget(self.conflict, 1)
        editor.box.addLayout(crow)

        self.errors = W.Card(name="errorBox", with_shadow=False, margins=(12, 10, 12, 10))
        self.error_label = W.label("", wrap=True)
        self.errors.box.addWidget(self.error_label)
        self.errors.hide()
        editor.box.addWidget(self.errors)

        btns = QHBoxLayout()
        self.test_btn = W.make_button("Test on folder…", "soft", "play", "Dry run: shows which files would be affected")
        self.test_btn.clicked.connect(self.test_rule)
        cancel = W.make_button("Cancel / New")
        cancel.clicked.connect(self.reset)
        self.save_btn = W.make_button("Save Rule", "primary", "check")
        self.save_btn.clicked.connect(self.save)
        btns.addWidget(self.test_btn)
        btns.addStretch()
        btns.addWidget(cancel)
        btns.addWidget(self.save_btn)
        editor.box.addLayout(btns)
        cols.addWidget(editor, 3)

        # ----- saved rules ----------------------------------------------------------
        saved = W.Card()
        saved.add_title("Saved Rules", "list")
        self.saved_list = QVBoxLayout()
        self.saved_list.setSpacing(8)
        saved.box.addLayout(self.saved_list)
        saved.box.addStretch()
        cols.addWidget(saved, 2)
        self.body.addStretch()
        self.reset()

    def _step(self, n: int, title: str, hint: str) -> QHBoxLayout:
        row = QHBoxLayout()
        badge = QLabel(str(n))
        badge.setFixedSize(24, 24)
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        badge.setStyleSheet("background:#705D50;color:white;border-radius:12px;font-weight:700;")
        col = QVBoxLayout()
        col.setSpacing(0)
        col.addWidget(W.label(title, "sectionTitle"))
        col.addWidget(W.label(hint, muted=True))
        row.addWidget(badge, 0, Qt.AlignmentFlag.AlignTop)
        row.addLayout(col, 1)
        return row

    # -- editor state -----------------------------------------------------------------
    def add_condition(self, field: str = "extension", value: str = "") -> None:
        if len(self.cond_rows) >= 10:
            return
        row = ConditionRow(self._remove_condition, field, value)
        self.cond_rows.append(row)
        self.cond_box.addWidget(row)

    def _remove_condition(self, row: ConditionRow) -> None:
        self.cond_rows.remove(row)
        row.setParent(None)
        row.deleteLater()

    def _action_changed(self) -> None:
        kind = self.action.currentData()
        self.dest.setVisible(kind in ("move", "copy"))
        self.rename_box.setVisible(kind == "rename")

    def reset(self) -> None:
        self.editing_id, self.origin = None, "manual"
        self.mode_label.setText("New rule")
        self.name.clear()
        self.desc.clear()
        self.trigger.setCurrentIndex(0)
        self.source.setText("")
        for row in list(self.cond_rows):
            self._remove_condition(row)
        self.add_condition()
        self.action.setCurrentIndex(0)
        self.dest.setText("")
        self.prefix.clear()
        self.suffix.clear()
        self.add_date.setChecked(False)
        self.date_fmt.setText("YYYY-MM-DD")
        self.conflict.setCurrentIndex(0)
        self.errors.hide()
        self._action_changed()

    def load_spec(self, spec: RuleSpec, rule_id: int | None = None, origin: str = "manual") -> None:
        self.reset()
        self.editing_id, self.origin = rule_id, origin
        self.mode_label.setText(f"Editing rule #{rule_id}" if rule_id else "New rule (from suggestion)")
        self.name.setText(spec.name)
        self.desc.setText(spec.description)
        self.trigger.setCurrentIndex(self.trigger.findData(spec.trigger))
        self.source.setText(spec.source_folder or "")
        for row in list(self.cond_rows):
            self._remove_condition(row)
        for c in spec.conditions:
            self.add_condition(c.field, ", ".join(c.value) if isinstance(c.value, list) else str(c.value))
        a = spec.action
        self.action.setCurrentIndex(self.action.findData(a.type))
        self.dest.setText(a.destination or "")
        self.prefix.setText(a.prefix)
        self.suffix.setText(a.suffix)
        self.add_date.setChecked(a.add_date)
        self.date_fmt.setText(a.date_format)
        self.conflict.setCurrentIndex(self.conflict.findData(a.conflict))
        self._action_changed()

    def edit_rule(self, rule_id: int) -> None:
        rule = self.ctx.repos.rules.get(rule_id)
        if rule is None:
            return
        try:
            self.load_spec(self.ctx.repos.rules.to_spec(rule), rule_id, rule.origin)
        except Exception as exc:
            W.show_error(self, "Rule", str(exc))

    def build_spec(self) -> tuple[RuleSpec | None, list[str]]:
        kind = self.action.currentData()
        action = {"type": kind, "conflict": self.conflict.currentData()}
        if kind in ("move", "copy"):
            action["destination"] = self.dest.text()
        else:
            action.update(prefix=self.prefix.text(), suffix=self.suffix.text(), add_date=self.add_date.isChecked(),
                          date_format=self.date_fmt.text().strip() or "YYYY-MM-DD")
        data = {
            "name": self.name.text(), "description": self.desc.text(), "trigger": self.trigger.currentData(),
            "source_folder": self.source.text() or None,
            "conditions": [r.data() for r in self.cond_rows if r.value.text().strip()], "action": action,
        }
        return validate_rule(data)

    def _show_errors(self, errors: list[str]) -> None:
        self.error_label.setText("Please fix the following:\n" + "\n".join(f"• {e}" for e in errors))
        self.errors.show()

    def save(self) -> bool:
        spec, errors = self.build_spec()
        if spec is None:
            self._show_errors(errors)
            return False
        self.errors.hide()
        try:
            if self.editing_id:
                self.ctx.repos.rules.update(self.editing_id, spec)
            else:
                created = self.ctx.repos.rules.create(spec, origin=self.origin)
                self.editing_id = created.id
            self.ctx.repos.activity.add(f"Rule saved: {spec.name}", "info", spec.summary(), source="manual")
        except Exception as exc:
            W.show_error(self, "Could not save the rule", str(exc))
            return False
        self.mode_label.setText(f"Editing rule #{self.editing_id}")
        self.refresh()
        return True

    def test_rule(self) -> None:
        spec, errors = self.build_spec()
        if spec is None:
            self._show_errors(errors)
            return
        folder = self.source.text()
        if not folder:
            from PySide6.QtWidgets import QFileDialog
            folder = QFileDialog.getExistingDirectory(self, "Folder to test the rule on")
            if not folder:
                return
        tmp = Rule(name=spec.name, trigger=spec.trigger, conditions=[c.model_dump(mode="json") for c in spec.conditions],
                   action=spec.action.model_dump(mode="json"), enabled=True)
        try:
            planned = self.ctx.engine.preview_folder(tmp, folder)
        except (PathSafetyError, Exception) as exc:
            W.show_error(self, "Test failed", str(exc))
            return
        if not planned:
            W.show_info(self, "Test result", "No files in this folder would be affected.")
        else:
            lines = [f"{p.source.name}  →  {p.destination}" for p in planned[:15]]
            W.show_info(self, "Test result (nothing was changed)", f"{len(planned)} file(s) would be affected.", "\n".join(lines))

    # -- saved list ----------------------------------------------------------------------
    def refresh(self) -> None:
        while self.saved_list.count():
            w = self.saved_list.takeAt(0).widget()
            if w:
                w.setParent(None)
                w.deleteLater()
        rules = self.ctx.repos.rules.list()
        if not rules:
            self.saved_list.addWidget(W.EmptyState("No rules saved yet."))
            return
        for rule in rules:
            box = W.Card(name="innerCard", with_shadow=False, margins=(12, 8, 8, 8), spacing=2)
            row = QHBoxLayout()
            col = QVBoxLayout()
            col.setSpacing(0)
            t = W.label(rule.name)
            t.setStyleSheet("font-weight:600;")
            d = W.label(rule.description or TRIGGER_LABELS.get(rule.trigger, ""), muted=True)
            d.setToolTip(rule.description)
            d.setText(d.fontMetrics().elidedText(d.text(), Qt.TextElideMode.ElideRight, 230))
            col.addWidget(t)
            col.addWidget(d)
            row.addLayout(col, 1)
            sw = W.ToggleSwitch(rule.enabled)
            sw.toggled.connect(lambda on, rid=rule.id: self.ctx.repos.rules.set_enabled(rid, on))
            ed = W.tool_button("edit", "Edit")
            ed.clicked.connect(lambda _=False, rid=rule.id: self.edit_rule(rid))
            de = W.tool_button("trash", "Delete", "#A5483B")
            de.clicked.connect(lambda _=False, rid=rule.id, nm=rule.name: self.delete_rule(rid, nm))
            for w in (sw, ed, de):
                row.addWidget(w)
            box.box.addLayout(row)
            self.saved_list.addWidget(box)

    def delete_rule(self, rule_id: int, name: str) -> None:
        if W.confirm(self, "Delete rule", f"Delete the rule “{name}”? Files are not affected.", ok_text="Delete"):
            self.ctx.repos.rules.delete(rule_id)
            if self.editing_id == rule_id:
                self.reset()
            self.refresh()

    def on_data_changed(self, kind: str) -> None:
        if kind == "rules":
            self.refresh()
