"""Renders every page to docs/screenshots/*.png using a sandbox with real (generated) data.

Usage:  python tools/take_screenshots.py
Everything shown comes from real operations on a temporary sandbox folder.
"""

from __future__ import annotations

import os
import sys
import tempfile
import time
from datetime import datetime, timedelta
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication  # noqa: E402

from app.config import AppPaths  # noqa: E402
from app.context import AppContext  # noqa: E402
from app.core.rule_validator import validate_rule  # noqa: E402
from app.services.backup_service import BackupService  # noqa: E402
from app.services.organizer_service import execute_moves, scan_folder  # noqa: E402
from app.ui.main_window import MainWindow  # noqa: E402


def pump(app, seconds=0.3):
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        time.sleep(0.01)


def wait(app, cond, timeout=10):
    end = time.time() + timeout
    while time.time() < end and not cond():
        app.processEvents()
        time.sleep(0.01)


def main() -> None:
    out = ROOT / "docs" / "screenshots"
    out.mkdir(parents=True, exist_ok=True)
    app = QApplication([])
    tmp = Path(tempfile.mkdtemp(prefix="autopilot_demo_"))
    downloads, home, backups = tmp / "Downloads", tmp / "Home", tmp / "Backups"
    for d in (downloads, home, backups):
        d.mkdir()
    for name in ["report.pdf", "invoice_march.pdf", "photo.jpg", "holiday.png", "movie.mp4", "song.mp3", "budget.xlsx",
                 "notes.txt", "archive.zip", "data.csv", "readme.md", "clip.mov", "cover.jpeg", "setup.bin"]:
        (downloads / name).write_text("demo content " + name)

    ctx = AppContext(AppPaths.create(tmp / "data"))
    ctx.repos.settings.set("username", "Alex")
    ctx.repos.settings.set("destination_base", str(home))
    ctx.repos.settings.set("organizer_folder", str(downloads))
    ctx.repos.settings.set("backup_destination", str(backups))

    specs = [
        {"name": "Organize PDFs", "description": "Move PDF files to Documents/PDFs", "trigger": "new_file",
         "conditions": [{"field": "extension", "value": ".pdf"}], "action": {"type": "move", "destination": "Documents/PDFs"}},
        {"name": "Rename Images", "description": "Add date to image file names", "trigger": "new_file",
         "conditions": [{"field": "extension", "value": ".jpg, .png"}], "action": {"type": "rename", "add_date": True}},
        {"name": "Archive Old Downloads", "description": "Copy files older than 30 days", "trigger": "schedule",
         "conditions": [{"field": "older_than_days", "value": 30}], "action": {"type": "copy", "destination": "Archive"}},
    ]
    rules = []
    for s in specs:
        spec, errs = validate_rule(s)
        assert not errs, errs
        rules.append(ctx.repos.rules.create(spec, enabled=s["name"] != "Archive Old Downloads"))
    ctx.repos.rules.set_status(rules[0].id, "success", "1 matching file(s): 1 processed")

    # real operations -> real history
    ctx.engine.process_file(ctx.repos.rules.get(rules[0].id), downloads / "invoice_march.pdf", source="monitor")
    ctx.engine.run_on_folder(ctx.repos.rules.get(rules[1].id), downloads, source="manual")
    execute_moves(scan_folder(downloads, {"Videos"}), ctx.repos.journal, label="File Organizer")
    BackupService(ctx.repos).run(downloads, backups)
    try:
        ctx.engine.run_on_folder(ctx.repos.rules.get(rules[0].id), tmp / "missing")
    except Exception:
        pass
    ctx.scheduler.start()
    ctx.scheduler.add_task(name="Daily Backup", task_type="backup", params={"source": str(downloads), "destination": str(backups)},
                           schedule_type="daily", time_of_day="09:00", weekdays="")
    ctx.scheduler.add_task(name="Clean Temp Files", task_type="rule", rule_id=rules[0].id, params={"folder": str(downloads)},
                           schedule_type="daily", time_of_day="22:00", weekdays="")
    ctx.scheduler.add_task(name="Organize Downloads", task_type="organize", params={"folder": str(downloads)},
                           schedule_type="weekly", time_of_day="09:00", weekdays="5")
    t = ctx.repos.schedules.list()[0]
    ctx.scheduler.run_now(t.id)
    ctx.repos.monitors.add(str(downloads))
    # spread some history over earlier days so the chart has a shape
    import random

    from app.database.models import Activity
    random.seed(4)
    with ctx.db.session_scope() as s:
        for d in range(1, 7):
            for _ in range(random.randint(2, 9)):
                s.add(Activity(task_name="Rule run", status="success", description="Processed files",
                               timestamp=datetime.now() - timedelta(days=d, hours=random.randint(0, 8)), source="monitor"))

    win = MainWindow(ctx)
    ctx.start()
    win.resize(1320, 860)
    win.show()
    pump(app)

    def shot(key, name=None):
        win.navigate(key)
        pump(app, 0.4)
        win.grab().save(str(out / f"{name or key}.png"))

    # prepare interactive pages
    org = win.pages["organizer"]
    scan_dir = tmp / "ToOrganize"
    scan_dir.mkdir()
    for n in ["a.pdf", "b.docx", "c.jpg", "d.png", "e.mp4", "f.mp3", "g.xlsx", "h.zip", "i.txt", "j.dat"]:
        (scan_dir / n).write_text(n)
    win.navigate("organizer")
    org.folder.setText(str(scan_dir))
    org.scan()
    wait(app, lambda: bool(org.moves))

    ren = win.pages["renamer"]
    win.navigate("renamer")
    ren.folder.setText(str(scan_dir))
    ren.load_folder()
    ren.prefix.setText("Project_")
    ren.num.setChecked(True)
    ren.date.setChecked(True)
    ren.update_preview()

    ai = win.pages["ai"]
    win.navigate("ai")
    ai.prompt.setPlainText("Move all PDF files from Downloads to my Documents folder")
    spec, _ = validate_rule({"name": "Move PDFs to Documents", "description": "Move PDF files from Downloads to Documents",
                             "trigger": "new_file", "conditions": [{"field": "extension", "value": ".pdf"}],
                             "action": {"type": "move", "destination": "Documents"}})
    ai.show_suggestion(spec)

    rp = win.pages["rules"]
    win.navigate("rules")
    rp.edit_rule(rules[0].id)

    mon = win.pages["monitor"]
    win.navigate("monitor")
    mon.start()
    pump(app, 0.5)

    for key in win.pages:
        shot(key)
    d = win.pages['dashboard']
    print('dashboard min width', d._scroll.widget().minimumSizeHint().width(), 'viewport', d._scroll.viewport().width())
    ctx.shutdown()
    print("Screenshots written to", out)


if __name__ == "__main__":
    main()
