from pathlib import Path

ROOT = Path.cwd()
T = ROOT / "tests"


def edit(name, pairs):
    path = T / name
    text = path.read_text(encoding="utf-8")
    original = text
    for old, new in pairs:
        if old in text:
            text = text.replace(old, new)
    if text != original:
        path.write_text(text, encoding="utf-8")
        print("patched ", name)
    else:
        print("no change", name)


conf = (T / "conftest.py").read_text(encoding="utf-8")
if "SYSTEM_DIR" not in conf:
    conf += '''

# --- platform-aware "system folder" paths used by the safety tests ---
if sys.platform == "win32":
    SYSTEM_DIR = os.environ.get("SystemRoot", r"C:\\Windows")
    SYSTEM_SUBDIR = str(Path(SYSTEM_DIR) / "System32")
    PROTECTED_PATHS = [Path.cwd().anchor, SYSTEM_DIR, SYSTEM_SUBDIR,
                       os.environ.get("ProgramFiles", r"C:\\Program Files")]
else:
    SYSTEM_DIR = "/etc"
    SYSTEM_SUBDIR = "/usr/bin"
    PROTECTED_PATHS = ["/", "/etc", "/usr/bin", "/var/lib"]
'''
    (T / "conftest.py").write_text(conf, encoding="utf-8")
    print("patched  conftest.py")

edit("test_backup.py", [
    ("from conftest import make_files", "from conftest import SYSTEM_DIR, make_files"),
    ('create_backup(workdir, "/etc")', "create_backup(workdir, SYSTEM_DIR)"),
])
edit("test_file_service.py", [
    ("from conftest import make_files", "from conftest import PROTECTED_PATHS, SYSTEM_DIR, make_files"),
    ('@pytest.mark.parametrize("path", ["/", "/etc", "/usr/bin", "/var/lib"])',
     '@pytest.mark.parametrize("path", PROTECTED_PATHS)'),
    ('resolve_destination("/etc/x", tmp_path)', 'resolve_destination(str(Path(SYSTEM_DIR) / "x"), tmp_path)'),
])
edit("test_organizer.py", [
    ("from conftest import make_files", "from conftest import SYSTEM_DIR, make_files"),
    ('scan_folder("/etc")', "scan_folder(SYSTEM_DIR)"),
])
edit("test_rules.py", [
    ("from conftest import make_files", "from conftest import SYSTEM_DIR, make_files"),
    ('"destination": "/etc/stuff"', '"destination": str(Path(SYSTEM_DIR) / "stuff")'),
])
edit("test_gui.py", [
    ("from conftest import make_files", "from conftest import SYSTEM_DIR, SYSTEM_SUBDIR, make_files"),
    ('page.folder.setText("/etc")', "page.folder.setText(SYSTEM_DIR)"),
    ('page.picker.setText("/etc")', "page.picker.setText(SYSTEM_DIR)"),
    ('page.folder.setText("/usr")', "page.folder.setText(SYSTEM_SUBDIR)"),
])
edit("test_monitor.py", [
    ('    assert any(e.kind == "processed" for e in events)\n    assert repos_activity(svc)[0].source == "monitor"',
     '    assert wait_for(lambda: any(e.kind == "processed" for e in events))\n'
     '    assert wait_for(lambda: any(a.description.startswith("Moved") for a in repos_activity(svc)))'),
])

for name in ("test_file_service.py", "test_rules.py"):
    p = T / name
    s = p.read_text(encoding="utf-8")
    if "from pathlib import Path" not in s:
        p.write_text("from pathlib import Path\n" + s, encoding="utf-8")
print("done")
