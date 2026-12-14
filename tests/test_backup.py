import pytest
from conftest import SYSTEM_DIR, make_files

from app.core.task_manager import CancelToken
from app.services.backup_service import BackupService, create_backup
from app.services.file_service import PathSafetyError


def test_backup_copies_and_verifies(workdir, tmp_path):
    make_files(workdir, ["a.txt"], "hello")
    make_files(workdir / "sub", ["b.txt"], "world")
    (workdir / "empty").mkdir()
    res = create_backup(workdir, tmp_path / "dest")
    assert res.status == "success" and res.copied == 2 and res.verified
    assert (res.destination / "sub" / "b.txt").read_text() == "world"
    assert (res.destination / "empty").is_dir()
    assert (workdir / "a.txt").exists()  # originals untouched


def test_destination_inside_source_is_rejected(workdir):
    with pytest.raises(PathSafetyError):
        create_backup(workdir, workdir / "backups")
    with pytest.raises(PathSafetyError):
        create_backup(workdir, workdir)


def test_missing_and_protected_paths(workdir, tmp_path):
    with pytest.raises(PathSafetyError):
        create_backup(tmp_path / "nope", tmp_path / "d")
    with pytest.raises(PathSafetyError):
        create_backup(workdir, SYSTEM_DIR)


def test_failure_is_reported_when_copy_differs(workdir, tmp_path, monkeypatch):
    make_files(workdir, ["a.txt", "b.txt"])
    import app.services.backup_service as bs
    calls = {"n": 0}
    real = bs.shutil.copy2

    def flaky(src, dst, **kw):
        calls["n"] += 1
        if calls["n"] == 1:
            raise PermissionError("denied")
        return real(src, dst, **kw)

    monkeypatch.setattr(bs.shutil, "copy2", flaky)
    res = create_backup(workdir, tmp_path / "dest")
    assert res.copied == 1 and len(res.failed) == 1 and res.status == "warning" and not res.verified


def test_cancel(workdir, tmp_path):
    make_files(workdir, ["a.txt", "b.txt"])
    t = CancelToken()
    t.cancel()
    res = create_backup(workdir, tmp_path / "dest", token=t)
    assert res.cancelled and res.copied == 0


def test_service_records_history_and_activity(workdir, tmp_path, repos):
    make_files(workdir, ["a.txt"])
    res = BackupService(repos).run(workdir, tmp_path / "dest")
    rec = repos.backups.list()[0]
    assert rec.status == "success" and rec.files_copied == 1 and rec.verified and rec.id == res.record_id
    assert repos.activity.list()[0].task_name == "Backup"


def test_service_records_failure(tmp_path, repos):
    with pytest.raises(PathSafetyError):
        BackupService(repos).run(tmp_path / "missing", tmp_path)
    assert repos.backups.list()[0].status == "error"
    assert repos.activity.list()[0].status == "error"
