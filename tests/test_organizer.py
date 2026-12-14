import pytest
from conftest import SYSTEM_DIR, make_files

from app.core.task_manager import CancelToken
from app.services.file_service import PathSafetyError, undo_batch
from app.services.organizer_service import category_for, execute_moves, scan_folder


def test_category_mapping(tmp_path):
    names = {"a.PDF": "Documents", "b.jpg": "Images", "c.mp4": "Videos", "d.mp3": "Audio",
             "e.xlsx": "Spreadsheets", "f.zip": "Archives", "g.xyz": "Others", "noext": "Others"}
    for n, cat in names.items():
        assert category_for(tmp_path / n).name == cat


def test_scan_builds_preview_without_touching_disk(workdir):
    make_files(workdir, ["a.pdf", "b.jpg", "c.mp4", "d.xyz", ".hidden", "x.crdownload"])
    moves = scan_folder(workdir)
    assert {m.source.name: m.category for m in moves} == {"a.pdf": "Documents", "b.jpg": "Images", "c.mp4": "Videos", "d.xyz": "Others"}
    assert all(m.source.exists() for m in moves)
    assert not (workdir / "Documents").exists()


def test_scan_respects_selected_categories_and_destinations(workdir, tmp_path):
    make_files(workdir, ["a.pdf", "b.jpg"])
    moves = scan_folder(workdir, {"Images"}, {"Images": "Pics"}, base_folder=tmp_path / "out")
    assert len(moves) == 1 and moves[0].destination == (tmp_path / "out" / "Pics" / "b.jpg").resolve()


def test_execute_moves_and_undo(workdir, repos):
    make_files(workdir, ["a.pdf", "b.jpg"])
    res = execute_moves(scan_folder(workdir), repos.journal)
    assert res.moved == 2 and not res.failed
    assert (workdir / "Documents" / "a.pdf").exists() and (workdir / "Images" / "b.jpg").exists()
    undo = undo_batch(res.batch_id, repos.journal)
    assert undo.restored == 2 and (workdir / "a.pdf").exists()


def test_name_collision_is_resolved_not_overwritten(workdir, repos):
    make_files(workdir / "Documents", ["a.pdf"], "old")
    make_files(workdir, ["a.pdf"], "new")
    moves = scan_folder(workdir)
    assert moves[0].renamed_to_avoid_overwrite and moves[0].destination.name == "a (1).pdf"
    execute_moves(moves, repos.journal)
    assert (workdir / "Documents" / "a.pdf").read_text() == "old"
    assert (workdir / "Documents" / "a (1).pdf").read_text() == "new"


def test_same_name_in_one_batch_gets_distinct_targets(workdir):
    make_files(workdir / "sub", ["a.pdf"])
    make_files(workdir, ["a.pdf"])
    moves = scan_folder(workdir, recursive=True)
    assert len({str(m.destination) for m in moves}) == len(moves) == 2


def test_unchecked_items_are_not_moved(workdir):
    make_files(workdir, ["a.pdf", "b.pdf"])
    moves = scan_folder(workdir)
    moves[0].include = False
    res = execute_moves(moves)
    assert res.moved == 1 and res.skipped == 1


def test_invalid_and_protected_folders():
    with pytest.raises(PathSafetyError):
        scan_folder("/this/folder/does/not/exist")
    with pytest.raises(PathSafetyError):
        scan_folder(SYSTEM_DIR)
    with pytest.raises(PathSafetyError):
        scan_folder("")


def test_cancel_stops_work(workdir):
    make_files(workdir, ["a.pdf", "b.pdf", "c.pdf"])
    token = CancelToken()
    token.cancel()
    res = execute_moves(scan_folder(workdir), token=token)
    assert res.cancelled and res.moved == 0


def test_failure_is_reported_per_file(workdir):
    make_files(workdir, ["a.pdf", "b.pdf"])
    moves = scan_folder(workdir)
    moves[0].source.unlink()
    res = execute_moves(moves)
    assert res.moved == 1 and len(res.failed) == 1


def test_rescan_after_organising_proposes_nothing(workdir):
    make_files(workdir, ["a.pdf", "b.jpg"])
    execute_moves(scan_folder(workdir))
    assert scan_folder(workdir) == []
    # files already inside a category folder are not moved again when scanning recursively
    assert scan_folder(workdir, recursive=True) == []
