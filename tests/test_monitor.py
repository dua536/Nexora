import time

import pytest

from app.core.rule_validator import validate_rule
from app.services.monitor_service import FolderMonitorService


def wait_for(cond, timeout=10.0):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.05)
    return False


@pytest.fixture()
def setup(repos, engine, workdir, tmp_path):
    events = []
    repos.settings.set("destination_base", str(tmp_path / "base"))
    spec, errs = validate_rule({"name": "PDFs", "trigger": "new_file", "conditions": [{"field": "extension", "value": ".pdf"}],
                                "action": {"type": "move", "destination": "PDFs"}})
    assert not errs
    rule = repos.rules.create(spec)
    repos.monitors.add(str(workdir))
    svc = FolderMonitorService(repos, engine, on_event=events.append, stable_seconds=0.3)
    yield svc, events, rule, tmp_path / "base" / "PDFs"
    svc.stop()


def test_new_file_is_detected_and_moved_by_rule(setup, workdir):
    svc, events, rule, dest = setup
    assert svc.start() == [] and svc.is_running
    time.sleep(0.3)
    (workdir / "invoice.pdf").write_text("data")
    (workdir / "note.txt").write_text("data")
    assert wait_for(lambda: (dest / "invoice.pdf").exists())
    assert (workdir / "note.txt").exists()  # no matching rule -> untouched
    assert wait_for(lambda: any(e.kind == "processed" for e in events))
    assert wait_for(lambda: any(a.description.startswith("Moved") for a in repos_activity(svc)))


def repos_activity(svc):
    return svc.repos.activity.list(source="monitor")


def test_incomplete_files_are_not_processed_until_stable(setup, workdir):
    svc, events, rule, dest = setup
    svc.start()
    time.sleep(0.3)
    target = workdir / "big.pdf"
    with open(target, "w") as fh:
        for _ in range(6):
            fh.write("chunk")
            fh.flush()
            time.sleep(0.15)  # still writing: size keeps changing
            assert not (dest / "big.pdf").exists()
    assert wait_for(lambda: (dest / "big.pdf").exists())
    assert (dest / "big.pdf").read_text() == "chunk" * 6


def test_temp_download_files_are_ignored_then_renamed_file_processed(setup, workdir):
    svc, events, rule, dest = setup
    svc.start()
    time.sleep(0.3)
    part = workdir / "dl.pdf.crdownload"
    part.write_text("x")
    time.sleep(0.8)
    assert part.exists()
    part.rename(workdir / "dl.pdf")  # browser finishes the download
    assert wait_for(lambda: (dest / "dl.pdf").exists())


def test_duplicate_events_processed_once(setup, workdir):
    svc, events, rule, dest = setup
    svc.start()
    time.sleep(0.3)
    cfg = svc.repos.monitors.list()[0]
    f = workdir / "a.pdf"
    f.write_text("x")
    for _ in range(5):
        svc.submit(str(f), cfg)
    assert wait_for(lambda: (dest / "a.pdf").exists())
    time.sleep(0.8)
    assert len(list(dest.iterdir())) == 1
    assert len(svc.repos.activity.list(source="monitor", search="Moved")) == 1


def test_disabled_rule_is_not_applied(setup, workdir, repos):
    svc, events, rule, dest = setup
    repos.rules.set_enabled(rule.id, False)
    svc.start()
    time.sleep(0.3)
    (workdir / "a.pdf").write_text("x")
    time.sleep(1.2)
    assert (workdir / "a.pdf").exists()


def test_start_stop_status_and_bad_folder(repos, engine, tmp_path):
    repos.monitors.add(str(tmp_path / "missing"))
    svc = FolderMonitorService(repos, engine, stable_seconds=0.1)
    problems = svc.start()
    assert problems and not svc.is_running
    good = tmp_path / "good"
    good.mkdir()
    repos.monitors.add(str(good))
    problems = svc.start()
    assert svc.is_running and svc.watched == [str(good.resolve())] and len(problems) == 1
    svc.stop()
    assert not svc.is_running
