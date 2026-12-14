from pathlib import Path
import os
import time

import pytest
from conftest import SYSTEM_DIR, make_files

from app.core.automation_engine import matches
from app.core.rule_validator import validate_rule


def rule(**over):
    data = {"name": "R", "trigger": "new_file", "conditions": [{"field": "extension", "value": "pdf"}],
            "action": {"type": "move", "destination": "Docs"}}
    data.update(over)
    return data


def test_valid_rule_normalises_extension():
    spec, errs = validate_rule(rule())
    assert errs == [] and spec.conditions[0].value == [".pdf"]


@pytest.mark.parametrize("patch,fragment", [
    ({"name": "  "}, "name"),
    ({"trigger": "explode"}, "trigger"),
    ({"action": {"type": "delete"}}, "action"),
    ({"action": {"type": "move"}}, "destination"),
    ({"action": {"type": "move", "destination": "../../etc"}}, ".."),
    ({"action": {"type": "rename"}}, "prefix"),
    ({"action": {"type": "rename", "prefix": "a/b"}}, "Prefix"),
    ({"conditions": [{"field": "size_greater_mb", "value": "big"}]}, "number"),
    ({"conditions": [{"field": "extension", "value": "p d f!"}]}, "extension"),
    ({"conditions": [{"field": "shell", "value": "x"}]}, "conditions"),
    ({"action": {"type": "move", "destination": "x", "command": "rm -rf /"}}, "command"),
])
def test_invalid_rules_are_rejected(patch, fragment):
    spec, errs = validate_rule(rule(**patch))
    assert spec is None
    assert any(fragment.lower() in e.lower() for e in errs), errs


def test_non_dict_input_does_not_crash():
    spec, errs = validate_rule("not a rule")  # type: ignore[arg-type]
    assert spec is None and errs


def test_condition_matching(workdir):
    files = make_files(workdir, ["Report_final.PDF", "photo.jpg"])
    spec, _ = validate_rule(rule(conditions=[{"field": "extension", "value": ".pdf"}, {"field": "name_contains", "value": "report"}]))
    assert matches(spec, files[0]) and not matches(spec, files[1])
    big, _ = validate_rule(rule(conditions=[{"field": "size_greater_mb", "value": 1}]))
    assert not matches(big, files[0])
    old, _ = validate_rule(rule(conditions=[{"field": "older_than_days", "value": 30}]))
    assert not matches(old, files[0])
    os.utime(files[0], (time.time() - 40 * 86400,) * 2)
    assert matches(old, files[0])


def test_engine_moves_file_logs_and_journals(engine, repos, workdir, tmp_path):
    f = make_files(workdir, ["a.pdf", "b.txt"])
    repos.settings.set("destination_base", str(tmp_path / "base"))
    spec, _ = validate_rule(rule())
    r = repos.rules.create(spec)
    out = engine.process_file(repos.rules.get(r.id), f[0])
    assert out.status == "success"
    assert (tmp_path / "base" / "Docs" / "a.pdf").exists() and not f[0].exists()
    assert engine.process_file(repos.rules.get(r.id), f[1]).status == "no_match"
    assert repos.activity.list()[0].status == "success"
    assert repos.rules.get(r.id).last_status == "success"
    assert repos.journal.batches()[0]["done"] == 1


def test_engine_never_overwrites(engine, repos, workdir, tmp_path):
    f = make_files(workdir, ["a.pdf"], "new")
    dest = make_files(tmp_path / "base" / "Docs", ["a.pdf"], "old")
    repos.settings.set("destination_base", str(tmp_path / "base"))
    spec, _ = validate_rule(rule())
    r = repos.rules.create(spec)
    out = engine.process_file(repos.rules.get(r.id), f[0])
    assert out.status == "success"
    assert dest[0].read_text() == "old"
    assert (tmp_path / "base" / "Docs" / "a (1).pdf").read_text() == "new"


def test_conflict_skip_policy(engine, repos, workdir, tmp_path):
    f = make_files(workdir, ["a.pdf"])
    make_files(tmp_path / "base" / "Docs", ["a.pdf"])
    repos.settings.set("destination_base", str(tmp_path / "base"))
    spec, _ = validate_rule(rule(action={"type": "move", "destination": "Docs", "conflict": "skip"}))
    r = repos.rules.create(spec)
    assert engine.process_file(repos.rules.get(r.id), f[0]).status == "skipped"
    assert f[0].exists()


def test_rename_action_and_no_endless_prefixing(engine, repos, workdir):
    f = make_files(workdir, ["a.txt"])
    spec, _ = validate_rule(rule(conditions=[], action={"type": "rename", "prefix": "New_"}))
    r = repos.rules.create(spec)
    out = engine.process_file(repos.rules.get(r.id), f[0])
    assert out.new_path.name == "New_a.txt"
    assert engine.process_file(repos.rules.get(r.id), out.new_path).status == "skipped"


def test_protected_destination_is_blocked(engine, repos, workdir):
    f = make_files(workdir, ["a.pdf"])
    spec, _ = validate_rule(rule(action={"type": "move", "destination": str(Path(SYSTEM_DIR) / "stuff")}))
    r = repos.rules.create(spec)
    out = engine.process_file(repos.rules.get(r.id), f[0])
    assert out.status == "error" and f[0].exists()


def test_run_on_folder_and_preview(engine, repos, workdir, tmp_path):
    make_files(workdir, ["a.pdf", "b.pdf", "c.txt"])
    repos.settings.set("destination_base", str(tmp_path / "base"))
    spec, _ = validate_rule(rule(trigger="manual"))
    r = repos.rules.create(spec)
    rule_obj = repos.rules.get(r.id)
    preview = engine.preview_folder(rule_obj, workdir)
    assert sorted(p.source.name for p in preview) == ["a.pdf", "b.pdf"]
    res = engine.run_on_folder(rule_obj, workdir)
    assert res.matched == 2 and res.succeeded == 2 and not res.failed
    assert (workdir / "c.txt").exists()
    assert repos.activity.list()[0].description.startswith("Ran on")


def test_run_on_missing_folder_raises_and_logs(engine, repos, tmp_path):
    from app.services.file_service import PathSafetyError
    spec, _ = validate_rule(rule())
    r = repos.rules.create(spec)
    with pytest.raises(PathSafetyError):
        engine.run_on_folder(repos.rules.get(r.id), tmp_path / "nope")
    assert repos.activity.list()[0].status == "error"


def test_rule_summary_formats_numbers_cleanly():
    spec, _ = validate_rule(rule(conditions=[{"field": "older_than_days", "value": 30}, {"field": "size_greater_mb", "value": 2.5}]))
    assert "older than 30 days" in spec.summary() and "size > 2.5 MB" in spec.summary()
