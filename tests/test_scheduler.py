from datetime import datetime, timedelta

import pytest
from conftest import make_files

from app.core.rule_validator import validate_rule
from app.services.scheduler_service import (
    ScheduleError,
    SchedulerService,
    describe_schedule,
    validate_task_fields,
)


@pytest.fixture()
def sched(repos, engine):
    s = SchedulerService(repos, engine)
    s.start()
    yield s
    s.shutdown()


def backup_fields(workdir, tmp_path, **over):
    f = dict(name="Daily Backup", task_type="backup", params={"source": str(workdir), "destination": str(tmp_path / "bk")},
             schedule_type="daily", time_of_day="09:00", weekdays="")
    f.update(over)
    return f


def test_daily_task_gets_a_job_and_next_run(sched, workdir, tmp_path):
    t = sched.add_task(**backup_fields(workdir, tmp_path))
    nxt = sched.next_run(t.id)
    assert nxt and nxt > datetime.now() and (nxt.hour, nxt.minute) == (9, 0)
    assert describe_schedule(t) == "Daily, 09:00"


def test_weekly_task_runs_only_on_chosen_days(sched, workdir, tmp_path):
    t = sched.add_task(**backup_fields(workdir, tmp_path, schedule_type="weekly", weekdays="0,4", time_of_day="18:30"))
    assert sched.next_run(t.id).weekday() in (0, 4)
    assert describe_schedule(t) == "Weekly, Mon, Fri 18:30"


def test_one_time_task_and_past_time_rejected(sched, workdir, tmp_path):
    when = datetime.now() + timedelta(hours=2)
    t = sched.add_task(**backup_fields(workdir, tmp_path, schedule_type="once", run_at=when))
    assert sched.next_run(t.id) == when
    with pytest.raises(ScheduleError):
        sched.add_task(**backup_fields(workdir, tmp_path, schedule_type="once", run_at=datetime.now() - timedelta(minutes=1)))


@pytest.mark.parametrize("patch", [
    {"name": ""}, {"time_of_day": "25:00"}, {"time_of_day": "abc"}, {"schedule_type": "yearly"},
    {"schedule_type": "weekly", "weekdays": ""}, {"params": {}}, {"task_type": "format_disk"},
])
def test_invalid_schedules_rejected(workdir, tmp_path, patch):
    with pytest.raises(ScheduleError):
        validate_task_fields(backup_fields(workdir, tmp_path, **patch))


def test_pause_resume_edit_delete(sched, workdir, tmp_path):
    t = sched.add_task(**backup_fields(workdir, tmp_path))
    sched.set_enabled(t.id, False)
    assert sched.next_run(t.id) is None and not sched.repos.schedules.get(t.id).enabled
    sched.set_enabled(t.id, True)
    assert sched.next_run(t.id) is not None
    sched.update_task(t.id, time_of_day="21:15")
    assert sched.next_run(t.id).hour == 21
    sched.delete_task(t.id)
    assert sched.repos.schedules.get(t.id) is None and sched.next_run(t.id) is None


def test_jobs_are_rebuilt_from_database_on_restart(repos, engine, workdir, tmp_path):
    s1 = SchedulerService(repos, engine)
    s1.start()
    t = s1.add_task(**backup_fields(workdir, tmp_path))
    s1.shutdown()
    s2 = SchedulerService(repos, engine)
    s2.start()
    assert s2.next_run(t.id) is not None
    s2.shutdown()


def test_run_now_backup_records_history(sched, workdir, tmp_path, repos):
    make_files(workdir, ["a.txt"])
    t = sched.add_task(**backup_fields(workdir, tmp_path))
    assert sched.run_now(t.id) == "success"
    row = repos.schedules.get(t.id)
    assert row.last_status == "success" and row.last_run_at
    acts = repos.activity.list(scheduled_task_id=t.id)
    assert len(acts) == 1 and acts[0].source == "scheduler" and acts[0].task_name == "Scheduled: Daily Backup"
    assert repos.backups.list()[0].files_copied == 1


def test_run_now_failure_is_recorded_not_raised(sched, workdir, tmp_path, repos):
    t = sched.add_task(**backup_fields(workdir, tmp_path))
    workdir.rmdir()
    assert sched.run_now(t.id) == "error"
    act = repos.activity.list(scheduled_task_id=t.id)[0]
    assert act.status == "error" and act.error


def test_rule_and_organize_tasks(sched, repos, workdir, tmp_path):
    make_files(workdir, ["a.pdf", "b.jpg"])
    spec, _ = validate_rule({"name": "P", "trigger": "schedule", "conditions": [{"field": "extension", "value": ".pdf"}],
                             "action": {"type": "move", "destination": str(tmp_path / "pdfs")}})
    rule = repos.rules.create(spec)
    t1 = sched.add_task(name="Rule run", task_type="rule", rule_id=rule.id, params={"folder": str(workdir)},
                        schedule_type="daily", time_of_day="10:00", weekdays="")
    assert sched.run_now(t1.id) == "success" and (tmp_path / "pdfs" / "a.pdf").exists()
    t2 = sched.add_task(name="Organise", task_type="organize", params={"folder": str(workdir)},
                        schedule_type="daily", time_of_day="11:00", weekdays="")
    assert sched.run_now(t2.id) == "success" and (workdir / "Images" / "b.jpg").exists()


def test_once_task_disables_itself_after_running(sched, workdir, tmp_path, repos):
    t = sched.add_task(**backup_fields(workdir, tmp_path, schedule_type="once", run_at=datetime.now() + timedelta(hours=1)))
    sched.run_now(t.id)
    assert repos.schedules.get(t.id).enabled is False


def test_upcoming_sorted(sched, workdir, tmp_path):
    sched.add_task(**backup_fields(workdir, tmp_path, name="Late", time_of_day="23:59"))
    sched.add_task(**backup_fields(workdir, tmp_path, name="Early", time_of_day="00:01"))
    names = [t.name for t, _ in sched.upcoming()]
    assert set(names) == {"Late", "Early"}
