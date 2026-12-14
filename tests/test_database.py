import pytest
from sqlalchemy import text

from app.core.rule_validator import validate_rule
from app.database.connection import Database, DatabaseError, run_migrations
from app.database.repositories import Repositories


def _spec(name="Rule A"):
    spec, errs = validate_rule({"name": name, "trigger": "new_file", "conditions": [{"field": "extension", "value": ".pdf"}],
                                "action": {"type": "move", "destination": "Docs"}})
    assert not errs
    return spec


def test_initialize_creates_all_tables(db):
    with db.engine.connect() as c:
        names = {r[0] for r in c.execute(text("SELECT name FROM sqlite_master WHERE type='table'"))}
    assert {"settings", "rules", "scheduled_tasks", "activity", "backup_history", "monitor_configs", "operation_journal"} <= names


def test_data_persists_after_restart(tmp_path):
    path = tmp_path / "persist.db"
    d1 = Database(path)
    d1.initialize()
    r1 = Repositories(d1)
    r1.rules.create(_spec())
    r1.activity.add("Task", "success", "done")
    r1.settings.set("username", "Sara")
    d1.dispose()

    d2 = Database(path)
    d2.initialize()
    r2 = Repositories(d2)
    assert [r.name for r in r2.rules.list()] == ["Rule A"]
    assert r2.activity.list()[0].description == "done"
    assert r2.settings.get("username") == "Sara"
    d2.dispose()


def test_migrations_run_once_and_in_order(tmp_path):
    db = Database(tmp_path / "m.db")
    calls = []
    migrations = [(1, lambda e: calls.append(1)), (2, lambda e: calls.append(2))]
    db.initialize(migrations)
    assert calls == [1, 2]
    assert run_migrations(db.engine, migrations) == 2
    assert calls == [1, 2]  # not repeated
    migrations.append((3, lambda e: calls.append(3)))
    run_migrations(db.engine, migrations)
    assert calls == [1, 2, 3]


def test_settings_defaults_and_bool(repos):
    assert repos.settings.get("username") == "User"
    repos.settings.set("notifications", False)
    assert repos.settings.get_bool("notifications") is False
    assert repos.settings.get_int("groq_timeout") == 30


def test_rule_crud_filters_and_roundtrip(repos):
    r = repos.rules.create(_spec("Alpha"))
    repos.rules.create(_spec("Beta"), enabled=False)
    assert repos.rules.counts() == (2, 1)
    assert [x.name for x in repos.rules.list(search="alp")] == ["Alpha"]
    assert [x.name for x in repos.rules.list(status="disabled")] == ["Beta"]
    spec = repos.rules.to_spec(repos.rules.get(r.id))
    assert spec.action.destination == "Docs" and spec.conditions[0].value == [".pdf"]
    repos.rules.set_status(r.id, "error", "boom")
    assert [x.name for x in repos.rules.list(status="failed")] == ["Alpha"]
    repos.rules.delete(r.id)
    assert repos.rules.counts() == (1, 0)


def test_deleting_rule_keeps_activity_with_null_fk(repos):
    r = repos.rules.create(_spec())
    repos.activity.add("Rule run", "success", rule_id=r.id)
    repos.rules.delete(r.id)
    rows = repos.activity.list()
    assert len(rows) == 1 and rows[0].rule_id is None


def test_activity_filters_counts_and_chart_data(repos):
    repos.activity.add("A", "success", "organised files")
    repos.activity.add("B", "error", "disk full", error="boom", source="scheduler")
    assert repos.activity.counts() == {"success": 1, "error": 1}
    assert [a.task_name for a in repos.activity.list(status="error")] == ["B"]
    assert [a.task_name for a in repos.activity.list(search="organised")] == ["A"]
    assert [a.task_name for a in repos.activity.list(source="scheduler")] == ["B"]
    days = repos.activity.per_day(7)
    assert len(days) == 7 and days[-1][1] == 2 and sum(n for _, n in days[:-1]) == 0


def test_journal_batches(repos):
    b = repos.journal.new_batch()
    repos.journal.add(b, "move", "/a", "/b", label="Org")
    repos.journal.add(b, "copy", "/a", "/c", label="Org")
    summary = repos.journal.batches()[0]
    assert summary["total"] == 2 and summary["done"] == 2 and summary["undoable"] == 1


def test_database_error_is_wrapped(db):
    from sqlalchemy.exc import IntegrityError
    with pytest.raises(DatabaseError):
        with db.session_scope():
            raise IntegrityError("stmt", {}, Exception("x"))


def test_change_listener_is_notified(repos, db):
    seen = []
    db.subscribe(seen.append)
    repos.activity.add("x", "info")
    assert "activity" in seen
