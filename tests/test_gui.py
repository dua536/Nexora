"""GUI tests (pytest-qt, offscreen)."""

import json
import time

import pytest
from conftest import SYSTEM_DIR, SYSTEM_SUBDIR, make_files
from PySide6.QtCore import Qt

from app.ai.groq_client import GroqClient
from app.config import AppPaths
from app.context import AppContext
from app.core.rule_validator import validate_rule
from app.ui import widgets as W
from app.ui.main_window import NAV, MainWindow

GOOD = {"name": "PDFs", "description": "d", "trigger": "new_file",
        "conditions": [{"field": "extension", "value": ".pdf"}], "action": {"type": "move", "destination": "Docs"}}


@pytest.fixture()
def win(qtbot, tmp_path, monkeypatch):
    monkeypatch.setattr("app.context.get_api_key", lambda: None)
    monkeypatch.setattr(W, "confirm", lambda *a, **k: True)
    errors = []
    monkeypatch.setattr(W, "show_error", lambda parent, title, text, detail="": errors.append((title, text)))
    monkeypatch.setattr(W, "show_info", lambda *a, **k: None)
    ctx = AppContext(AppPaths.create(tmp_path / "data"))
    window = MainWindow(ctx)
    window.errors = errors
    qtbot.addWidget(window)
    ctx.start()
    window.show()
    yield window
    ctx.shutdown()


def rule_spec(**over):
    spec, errs = validate_rule({**GOOD, **over})
    assert not errs, errs
    return spec


def test_all_eleven_pages_exist_and_navigation_works(win, qtbot):
    assert [k for k, _, _ in NAV] == list(win.pages) and len(win.pages) == 11
    for key, _title, _ in NAV:
        qtbot.mouseClick(win.nav_buttons[key], Qt.MouseButton.LeftButton)
        assert win.stack.currentWidget() is win.pages[key]
        assert win.current_key() == key and win.nav_buttons[key].isChecked()


def test_dashboard_shows_real_database_numbers(win):
    r = win.ctx.repos
    d = win.pages["dashboard"]
    d.refresh()
    assert (d.s_total.value.text(), d.s_enabled.value.text(), d.s_done.value.text(), d.s_failed.value.text()) == ("0", "0", "0", "0")
    r.rules.create(rule_spec(name="A"))
    r.rules.create(rule_spec(name="B"), enabled=False)
    r.activity.add("t", "success")
    r.activity.add("t", "success")
    r.activity.add("t", "error", error="x")
    d.refresh()
    assert (d.s_total.value.text(), d.s_enabled.value.text(), d.s_done.value.text(), d.s_failed.value.text()) == ("2", "1", "2", "1")
    assert sum(d.chart.values) == 3


def test_dashboard_quick_actions_navigate(win):
    d = win.pages["dashboard"]
    d._go("backup")
    assert win.current_key() == "backup"


def test_rule_builder_saves_and_persists(win):
    page = win.pages["rules"]
    win.navigate("rules")
    page.name.setText("Organize PDF Files")
    page.cond_rows[0].value.setText("pdf")
    page.dest.setText("Documents/PDFs")
    assert page.save()
    rules = win.ctx.repos.rules.list()
    assert len(rules) == 1 and rules[0].action["destination"] == "Documents/PDFs"
    assert rules[0].conditions[0]["value"] == [".pdf"]


def test_rule_builder_shows_validation_errors(win):
    page = win.pages["rules"]
    win.navigate("rules")
    page.name.setText("")
    page.dest.setText("../../Windows")
    assert not page.save()
    assert not page.errors.isHidden()
    text = page.error_label.text().lower()
    assert "name" in text and ".." in text
    assert win.ctx.repos.rules.counts() == (0, 0)


def test_rule_builder_edit_and_delete(win):
    rid = win.ctx.repos.rules.create(rule_spec(name="Old")).id
    page = win.pages["rules"]
    win.navigate("rules")
    page.edit_rule(rid)
    assert page.name.text() == "Old"
    page.name.setText("New")
    assert page.save()
    assert win.ctx.repos.rules.get(rid).name == "New"
    page.delete_rule(rid, "New")
    assert win.ctx.repos.rules.counts() == (0, 0)


def test_automations_toggle_filter_search(win):
    r = win.ctx.repos
    a = r.rules.create(rule_spec(name="Alpha"))
    r.rules.create(rule_spec(name="Beta"))
    page = win.pages["automations"]
    win.navigate("automations")
    assert page.table.rowCount() == 2
    page.table.cellWidget(0, 5).findChild(W.ToggleSwitch).click()
    assert r.rules.get(a.id).enabled is False
    page.set_search("bet")
    assert page.table.rowCount() == 1
    page.set_search("")
    page.filter.setCurrentIndex(page.filter.findData("disabled"))
    assert page.table.rowCount() == 1 and page.table.item(0, 0).text() == "Alpha"


def test_organizer_full_flow_with_undo(win, qtbot, tmp_path):
    src = tmp_path / "dl"
    make_files(src, ["a.pdf", "b.jpg", "c.mp4"])
    page = win.pages["organizer"]
    win.navigate("organizer")
    page.folder.setText(str(src))
    page.scan()
    qtbot.waitUntil(lambda: len(page.moves) == 3, timeout=5000)
    assert page.table.rowCount() == 3 and page.go_btn.isEnabled()
    page.table.item(2, 0).setCheckState(Qt.CheckState.Unchecked)  # exclude c.mp4
    page.organize()
    qtbot.waitUntil(lambda: (src / "Documents" / "a.pdf").exists() and (src / "Images" / "b.jpg").exists(), timeout=5000)
    qtbot.waitUntil(lambda: page.last_batch is not None, timeout=5000)
    assert (src / "c.mp4").exists()
    assert win.ctx.repos.activity.list()[0].task_name == "File Organizer"
    page.undo()
    assert (src / "a.pdf").exists() and (src / "b.jpg").exists()


def test_organizer_invalid_folder_shows_error(win):
    page = win.pages["organizer"]
    page.folder.setText("/definitely/not/here")
    page.scan()
    assert win.errors and "does not exist" in win.errors[-1][1]
    page.folder.setText(SYSTEM_DIR)
    page.scan()
    assert "protected" in win.errors[-1][1]


def test_renamer_preview_duplicates_and_apply(win, qtbot, tmp_path):
    src = tmp_path / "r"
    files = make_files(src, ["a.txt", "b.txt"])
    page = win.pages["renamer"]
    win.navigate("renamer")
    page.set_files(files)
    page.prefix.setText("X_")
    assert [page.table.item(r, 2).text() for r in range(2)] == ["X_a.txt", "X_b.txt"]
    page.keep.setChecked(False)  # both become "X_.txt" -> duplicates
    assert all(p.status == "duplicate" for p in page.plans) and not page.go_btn.isEnabled()
    page.keep.setChecked(True)
    page.apply()
    qtbot.waitUntil(lambda: (src / "X_a.txt").exists() and (src / "X_b.txt").exists(), timeout=5000)
    qtbot.waitUntil(lambda: page.last_batch is not None, timeout=5000)
    page.undo()
    assert (src / "a.txt").exists() and not (src / "X_a.txt").exists()


def test_renamer_protected_folder_error(win):
    page = win.pages["renamer"]
    page.folder.setText(SYSTEM_SUBDIR)
    page.load_folder()
    assert win.errors


def test_monitor_page_add_remove_and_validation(win, tmp_path):
    page = win.pages["monitor"]
    win.navigate("monitor")
    page.picker.setText(SYSTEM_DIR)
    assert not page.add_folder() and win.errors
    folder = tmp_path / "watch"
    folder.mkdir()
    page.picker.setText(str(folder))
    assert page.add_folder() and page.table.rowCount() == 1
    cfg = win.ctx.repos.monitors.list()[0]
    page.remove_folder(cfg.id)
    assert page.table.rowCount() == 0


def test_monitor_page_start_stop_status(win, tmp_path):
    folder = tmp_path / "watch"
    folder.mkdir()
    win.ctx.repos.rules.create(rule_spec())
    win.ctx.repos.monitors.add(str(folder))
    page = win.pages["monitor"]
    win.navigate("monitor")
    page.start()
    assert win.ctx.monitor.is_running and page.badge.text() == "Running" and not page.start_btn.isEnabled()
    page.stop()
    assert not win.ctx.monitor.is_running and page.badge.text() == "Stopped"


def test_backup_page_flow_and_errors(win, qtbot, tmp_path):
    page = win.pages["backup"]
    win.navigate("backup")
    page.src.setText(str(tmp_path / "nope"))
    page.dst.setText(str(tmp_path / "bk"))
    page.start()
    assert win.errors
    src = tmp_path / "src"
    make_files(src, ["a.txt", "b.txt"])
    page.src.setText(str(src))
    page.start()
    qtbot.waitUntil(lambda: page.table.rowCount() == 1 and page.go.isEnabled(), timeout=8000)
    rec = win.ctx.repos.backups.list()[0]
    assert rec.status == "success" and rec.files_copied == 2


def test_scheduler_page_lists_tasks_and_pause(win, tmp_path):
    src = tmp_path / "s"
    src.mkdir()
    t = win.ctx.scheduler.add_task(name="Nightly", task_type="backup", params={"source": str(src), "destination": str(tmp_path / "d")},
                                   schedule_type="daily", time_of_day="23:00", weekdays="")
    page = win.pages["scheduler"]
    win.navigate("scheduler")
    assert page.table.rowCount() == 1 and page.table.item(0, 2).text() == "Daily, 23:00"
    page.toggle(t.id, False)
    assert win.ctx.repos.schedules.get(t.id).enabled is False and page.table.item(0, 3).text() == "Paused"
    page.delete_task(t.id, "Nightly")
    assert page.table.rowCount() == 0


def test_history_filters_and_details(win):
    r = win.ctx.repos.activity
    r.add("Alpha task", "success", "did a thing")
    r.add("Beta task", "error", "it broke", error="Traceback: boom", source="scheduler")
    page = win.pages["history"]
    win.navigate("history")
    assert page.table.rowCount() == 2
    page.set_filters(status="error")
    assert page.table.rowCount() == 1
    page.table.selectRow(0)
    assert "Traceback: boom" in page.detail.toPlainText()
    page.set_filters(search="alpha")
    assert page.table.rowCount() == 1 and page.table.item(0, 1).text() == "Alpha task"


def test_global_search_and_bell(win):
    win.ctx.repos.rules.create(rule_spec(name="Invoices"))
    win.search.setText("scheduler")
    win._global_search()
    assert win.current_key() == "scheduler"
    win.search.setText("invoices")
    win._global_search()
    assert win.current_key() == "automations" and win.pages["automations"].table.rowCount() == 1
    win.ctx.repos.activity.add("bad", "error", error="x")
    win._update_chrome()
    assert not win.badge.isHidden()
    win._open_errors()
    assert win.current_key() == "history" and win.pages["history"].status.currentData() == "error"


def test_settings_roundtrip_and_theme(win):
    page = win.pages["settings"]
    win.navigate("settings")
    page.username.setText("Sara")
    page.theme.setCurrentText("Light (Sand)")
    page.font.setCurrentText("Large")
    page.stable.setValue(5)
    page.save()
    s = win.ctx.repos.settings
    assert (s.get("username"), s.get("theme"), s.get("font_size"), s.get_int("stable_seconds")) == ("Sara", "Light (Sand)", "Large", 5)
    from PySide6.QtWidgets import QApplication
    sheet = QApplication.instance().styleSheet()
    assert "#FDFBF8" in sheet and "font-size: 15px" in sheet  # Sand palette + Large text applied
    win.navigate("dashboard")
    assert "Sara" in win.pages["dashboard"].welcome.text() and win.avatar.text() == "S"


def test_ai_page_save_edit_and_invalid_json(win):
    page = win.pages["ai"]
    win.navigate("ai")
    page.show_suggestion(rule_spec())
    assert page.save() and win.ctx.repos.rules.list()[0].origin == "ai"
    page.show_suggestion(rule_spec(name="Again"))
    page.editor.setPlainText("{ this is not json")
    assert not page.save()
    assert page.save_error.text()
    data = json.loads(json.dumps(GOOD))
    data["action"]["command"] = "del /f /q *"
    page.editor.setPlainText(json.dumps(data))
    assert not page.save() and "executable" in page.save_error.text()
    assert win.ctx.repos.rules.counts()[0] == 1


def test_ai_generate_without_key_shows_message_and_app_keeps_working(win, qtbot):
    page = win.pages["ai"]
    win.navigate("ai")
    assert not page.notice.isHidden()
    page.prompt.setPlainText("move pdfs")
    page.generate()
    qtbot.waitUntil(lambda: not page.error.isHidden(), timeout=5000)
    assert "API key" in page.error_text.text()
    win.navigate("dashboard")  # everything else still works
    assert win.current_key() == "dashboard"


def test_ai_generate_with_fake_sdk(win, qtbot, monkeypatch):
    class Sdk:
        class chat:
            class completions:
                @staticmethod
                def create(**kw):
                    msg = type("M", (), {"content": json.dumps(GOOD)})
                    return type("R", (), {"choices": [type("C", (), {"message": msg})]})
    monkeypatch.setattr(win.ctx, "groq_client", lambda: GroqClient(lambda: "k", sdk_factory=lambda k, t: Sdk))
    page = win.pages["ai"]
    win.navigate("ai")
    page.prompt.setPlainText("Move PDFs to Docs")
    page.generate()
    qtbot.waitUntil(lambda: not page.result.isHidden(), timeout=5000)
    assert "Move to Docs" in page.summary.text()
    assert json.loads(page.editor.toPlainText())["name"] == "PDFs"


def test_settings_test_connection_failure_message(win, qtbot):
    page = win.pages["settings"]
    win.navigate("settings")
    page.test_connection()
    qtbot.waitUntil(lambda: page.test_btn.isEnabled(), timeout=5000)
    assert "API key" in page.test_result.text() and page.ai_badge.text() == "Connection failed"


def test_stylesheet_uses_palette(win):
    from app.ui.theme import build_stylesheet
    qss = build_stylesheet()
    for color in ("#F6F3EF", "#FAF8F5", "#705D50", "#59483D", "#453A32", "#E8E1D9"):
        assert color in qss
    assert "@" not in qss.replace("@media", "")


def test_task_dialog_builds_valid_tasks_for_every_schedule_type(win, tmp_path):
    from datetime import datetime, timedelta

    from PySide6.QtCore import QDateTime, QTime

    from app.ui.scheduler import TaskDialog

    src, dst = tmp_path / "s", tmp_path / "d"
    src.mkdir()
    dlg = TaskDialog(win.ctx, win)
    dlg.name.setText("Weekly backup")
    dlg.type.setCurrentIndex(dlg.type.findData("backup"))
    dlg.bk_src.setText(str(src))
    dlg.bk_dst.setText(str(dst))
    dlg.stype.setCurrentIndex(dlg.stype.findData("weekly"))
    dlg.t_weekly.setTime(QTime(18, 30))
    dlg.days[0].setChecked(True)
    dlg.days[4].setChecked(True)
    fields = dlg.collect()
    assert fields["weekdays"] == "0,4" and fields["time_of_day"] == "18:30" and fields["task_type"] == "backup"
    task = win.ctx.scheduler.add_task(**fields)
    assert win.ctx.scheduler.next_run(task.id).weekday() in (0, 4)

    dlg.stype.setCurrentIndex(dlg.stype.findData("once"))
    dlg.dt.setDateTime(QDateTime.currentDateTime().addDays(2))
    once = dlg.collect()
    assert once["run_at"] > datetime.now() + timedelta(days=1)
    win.ctx.scheduler.add_task(**{**once, "name": "One shot"})

    # editing loads the stored values back into the dialog
    edit = TaskDialog(win.ctx, win, win.ctx.repos.schedules.get(task.id))
    assert edit.name.text() == "Weekly backup" and edit.stype.currentData() == "weekly"
    assert [c.isChecked() for c in edit.days][:5] == [True, False, False, False, True]
    assert edit.bk_src.text() == str(src)


def test_task_dialog_requires_ack_for_unattended_organize(win, tmp_path):
    from app.ui.scheduler import TaskDialog

    dlg = TaskDialog(win.ctx, win)
    dlg.name.setText("Org")
    dlg.type.setCurrentIndex(dlg.type.findData("organize"))
    dlg.org_folder.setText(str(tmp_path))
    dlg._accept()
    assert dlg.fields == {} and "confirm" in dlg.error.text().lower()
    dlg.org_ack.setChecked(True)
    dlg._accept()
    assert dlg.fields["task_type"] == "organize"


def test_monitor_events_reach_the_live_log(win, qtbot, tmp_path):
    folder = tmp_path / "in"
    folder.mkdir()
    win.ctx.repos.settings.set("destination_base", str(tmp_path / "out"))
    win.ctx.repos.rules.create(rule_spec())
    win.ctx.repos.monitors.add(str(folder))
    win.ctx.monitor._stable_override = 0.3
    page = win.pages["monitor"]
    win.navigate("monitor")
    page.start()
    time.sleep(0.3)
    (folder / "x.pdf").write_text("data")
    qtbot.waitUntil(lambda: (tmp_path / "out" / "Docs" / "x.pdf").exists(), timeout=10000)
    qtbot.waitUntil(lambda: "x.pdf" in page.log.toPlainText() and "✓" in page.log.toPlainText(), timeout=5000)
    page.stop()
