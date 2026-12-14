"""Application configuration: paths, constants and environment loading."""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

APP_NAME = "NEXORA"
APP_VERSION = "1.0.0"
KEYRING_SERVICE = "AutoPilotPro"
KEYRING_USER = "groq_api_key"
DEFAULT_GROQ_MODEL = "llama-3.3-70b-versatile"


def resource_path(relative: str) -> Path:
    """Locate a bundled resource both in development and inside a PyInstaller build."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base / relative


def default_data_dir() -> Path:
    override = os.environ.get("AUTOPILOT_DATA_DIR")
    if override:
        return Path(override).expanduser()
    if sys.platform == "win32":
        root = Path(os.environ.get("APPDATA") or (Path.home() / "AppData" / "Roaming"))
        return root / "AutoPilotPro"
    return Path.home() / ".autopilot_pro"


@dataclass(frozen=True)
class AppPaths:
    data_dir: Path
    db_file: Path
    log_dir: Path
    log_file: Path

    @classmethod
    def create(cls, data_dir: Path | None = None) -> AppPaths:
        data = Path(data_dir) if data_dir else default_data_dir()
        logs = data / "logs"
        logs.mkdir(parents=True, exist_ok=True)
        return cls(data, data / "autopilot_pro.db", logs, logs / "autopilot_pro.log")


def load_environment() -> None:
    """Load .env files (current directory, executable directory, data directory)."""
    load_dotenv(override=False)
    if getattr(sys, "frozen", False):
        load_dotenv(Path(sys.executable).parent / ".env", override=False)
    load_dotenv(default_data_dir() / ".env", override=False)


ASSETS_DIR = resource_path("assets")
ICONS_DIR = ASSETS_DIR / "icons"
IMAGES_DIR = ASSETS_DIR / "images"
STYLES_DIR = resource_path("app/styles")
