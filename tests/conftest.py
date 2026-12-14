import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest

from app.core.automation_engine import AutomationEngine
from app.database.connection import Database
from app.database.repositories import Repositories


@pytest.fixture()
def db(tmp_path):
    database = Database(tmp_path / "test.db")
    database.initialize()
    yield database
    database.dispose()


@pytest.fixture()
def repos(db):
    return Repositories(db)


@pytest.fixture()
def engine(repos):
    return AutomationEngine(repos)


@pytest.fixture()
def workdir(tmp_path):
    d = tmp_path / "work"
    d.mkdir()
    return d


def make_files(folder: Path, names, content="x"):
    folder.mkdir(parents=True, exist_ok=True)
    out = []
    for n in names:
        p = folder / n
        p.write_text(content)
        out.append(p)
    return out


# --- platform-aware "system folder" paths used by the safety tests ---
if sys.platform == "win32":
    SYSTEM_DIR = os.environ.get("SystemRoot", r"C:\Windows")
    SYSTEM_SUBDIR = str(Path(SYSTEM_DIR) / "System32")
    PROTECTED_PATHS = [Path.cwd().anchor, SYSTEM_DIR, SYSTEM_SUBDIR,
                       os.environ.get("ProgramFiles", r"C:\Program Files")]
else:
    SYSTEM_DIR = "/etc"
    SYSTEM_SUBDIR = "/usr/bin"
    PROTECTED_PATHS = ["/", "/etc", "/usr/bin", "/var/lib"]
