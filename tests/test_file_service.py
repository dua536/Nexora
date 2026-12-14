from pathlib import Path
import pytest
from conftest import PROTECTED_PATHS, SYSTEM_DIR, make_files

from app.services.file_service import (
    PathSafetyError,
    is_temp_file,
    protection_reason,
    resolve_destination,
    safe_move,
    undo_batch,
    unique_path,
    validate_directory,
    wait_until_stable,
)


def test_validate_directory_errors(tmp_path):
    with pytest.raises(PathSafetyError):
        validate_directory("")
    with pytest.raises(PathSafetyError):
        validate_directory(tmp_path / "missing")
    f = make_files(tmp_path, ["file.txt"])[0]
    with pytest.raises(PathSafetyError):
        validate_directory(f)
    with pytest.raises(PathSafetyError):
        validate_directory(str(tmp_path) + "/../" + tmp_path.name)
    assert validate_directory(tmp_path) == tmp_path.resolve()


@pytest.mark.parametrize("path", PROTECTED_PATHS)
def test_system_directories_are_protected(path):
    assert protection_reason(path)
    with pytest.raises(PathSafetyError):
        validate_directory(path)


def test_home_folder_itself_is_protected():
    from pathlib import Path
    assert protection_reason(Path.home())


def test_resolve_destination(tmp_path):
    assert resolve_destination("Docs/PDF", tmp_path) == (tmp_path / "Docs" / "PDF").resolve()
    with pytest.raises(PathSafetyError):
        resolve_destination("../escape", tmp_path)
    with pytest.raises(PathSafetyError):
        resolve_destination("a/../../b", tmp_path)
    with pytest.raises(PathSafetyError):
        resolve_destination(str(Path(SYSTEM_DIR) / "x"), tmp_path)
    assert resolve_destination(str(tmp_path / "abs"), tmp_path / "other") == (tmp_path / "abs").resolve()


def test_unique_path_and_reserved(tmp_path):
    make_files(tmp_path, ["a.txt", "a (1).txt"])
    assert unique_path(tmp_path / "a.txt").name == "a (2).txt"
    reserved = {str(tmp_path / "b.txt").casefold()}
    assert unique_path(tmp_path / "b.txt", reserved).name == "b (1).txt"


def test_safe_move_refuses_overwrite(tmp_path):
    a, b = make_files(tmp_path, ["a.txt", "b.txt"])
    with pytest.raises(FileExistsError):
        safe_move(a, b)
    assert a.exists() and b.exists()


def test_wait_until_stable(tmp_path):
    f = make_files(tmp_path, ["a.txt"])[0]
    assert wait_until_stable(f, stable_for=0.2, timeout=3, poll=0.05)
    assert not wait_until_stable(tmp_path / "gone.txt", stable_for=0.1, timeout=1)


def test_temp_file_detection():
    assert is_temp_file("x.crdownload") and is_temp_file("~$doc.docx") and not is_temp_file("x.pdf")


def test_undo_batch_restores_and_never_overwrites(repos, tmp_path):
    a = make_files(tmp_path / "src", ["a.txt", "b.txt"])
    batch = repos.journal.new_batch()
    for f in a:
        dst = tmp_path / "dst" / f.name
        safe_move(f, dst)
        repos.journal.add(batch, "move", str(f), str(dst))
    (tmp_path / "src" / "b.txt").write_text("occupied")  # original location taken
    res = undo_batch(batch, repos.journal)
    assert res.restored == 1 and len(res.failed) == 1
    assert (tmp_path / "src" / "a.txt").exists()
    assert (tmp_path / "dst" / "b.txt").exists() and (tmp_path / "src" / "b.txt").read_text() == "occupied"

