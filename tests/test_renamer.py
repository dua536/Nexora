from datetime import datetime

from conftest import make_files

from app.services.file_service import undo_batch
from app.services.rename_service import RenameOptions, apply_renames, build_preview, to_strftime

NOW = datetime(2025, 4, 26, 10, 0, 0)


def names(plans):
    return [p.new_name for p in plans]


def test_prefix_suffix(workdir):
    files = make_files(workdir, ["report.pdf", "notes.txt"])
    plans = build_preview(files, RenameOptions(prefix="Project_", suffix="_v1"), NOW)
    assert names(plans) == ["Project_report_v1.pdf", "Project_notes_v1.txt"]


def test_find_replace_case_options(workdir):
    files = make_files(workdir, ["Old_file.txt", "old_two.txt"])
    assert names(build_preview(files, RenameOptions(find="old", replace="new"), NOW)) == ["Old_file.txt", "new_two.txt"]
    assert names(build_preview(files, RenameOptions(find="old", replace="new", case_sensitive=False), NOW)) == ["new_file.txt", "new_two.txt"]


def test_numbering_and_date(workdir):
    files = make_files(workdir, ["a.pdf", "b.pdf"])
    opts = RenameOptions(prefix="Project_", keep_name=False, numbering=True, start=1, padding=2, date=True)
    assert names(build_preview(files, opts, NOW)) == ["Project_01_2025-04-26.pdf", "Project_02_2025-04-26.pdf"]
    opts = RenameOptions(numbering=True, start=10, step=5, padding=3)
    assert names(build_preview(files, opts, NOW)) == ["a_010.pdf", "b_015.pdf"]


def test_date_from_modified_time(workdir):
    import os
    f = make_files(workdir, ["a.txt"])[0]
    ts = datetime(2020, 1, 2, 3, 4, 5).timestamp()
    os.utime(f, (ts, ts))
    plans = build_preview([f], RenameOptions(date=True, date_source="modified", date_format="YYYYMMDD"), NOW)
    assert plans[0].new_name == "a_20200102.txt"


def test_date_token_conversion():
    assert to_strftime("YYYY-MM-DD HH.mm.ss") == "%Y-%m-%d %H.%M.%S"


def test_duplicate_names_are_detected(workdir):
    files = make_files(workdir, ["a.txt", "b.txt"])
    plans = build_preview(files, RenameOptions(keep_name=False, prefix="same"), NOW)
    assert [p.status for p in plans] == ["duplicate", "duplicate"]
    assert apply_renames(plans).renamed == 0
    assert all(f.exists() for f in files)


def test_existing_file_conflict(workdir):
    files = make_files(workdir, ["a.txt", "P_a.txt"])
    plans = build_preview(files[:1], RenameOptions(prefix="P_"), NOW)
    assert plans[0].status == "exists"


def test_invalid_and_unchanged(workdir):
    files = make_files(workdir, ["a.txt"])
    assert build_preview(files, RenameOptions(), NOW)[0].status == "unchanged"
    assert build_preview(files, RenameOptions(keep_name=False), NOW)[0].status == "invalid"
    assert build_preview(files, RenameOptions(prefix="a?b"), NOW)[0].status == "invalid"
    assert build_preview(files, RenameOptions(keep_name=False, prefix="CON"), NOW)[0].status == "invalid"


def test_apply_and_undo(workdir, repos):
    files = make_files(workdir, ["a.txt", "b.txt"])
    plans = build_preview(files, RenameOptions(prefix="X_"), NOW)
    res = apply_renames(plans, repos.journal)
    assert res.renamed == 2 and (workdir / "X_a.txt").exists()
    assert undo_batch(res.batch_id, repos.journal).restored == 2
    assert (workdir / "a.txt").exists() and not (workdir / "X_a.txt").exists()


def test_chain_rename_numbering_does_not_clash(workdir, repos):
    # 1.txt,2.txt shifted by one: targets overlap with sources
    files = make_files(workdir, ["1.txt", "2.txt"])
    for f in files:
        f.write_text(f.stem)
    plans = build_preview(files, RenameOptions(keep_name=False, numbering=True, start=2, padding=1), NOW)
    assert [p.status for p in plans] == ["ok", "unchanged"] or [p.new_name for p in plans] == ["2.txt", "3.txt"]
    res = apply_renames(plans, repos.journal)
    assert not res.failed
    assert (workdir / "3.txt").read_text() == "2" and (workdir / "2.txt").read_text() == "1"


def test_unchecked_rows_skipped(workdir):
    files = make_files(workdir, ["a.txt", "b.txt"])
    plans = build_preview(files, RenameOptions(prefix="X_"), NOW)
    plans[0].include = False
    assert apply_renames(plans).renamed == 1 and (workdir / "a.txt").exists()
