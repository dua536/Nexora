"""Theme palettes and stylesheet loader."""

from __future__ import annotations

from PySide6.QtWidgets import QApplication

from ..config import ASSETS_DIR, STYLES_DIR

BASE = {
    "bg": "#FFFFFF", "sidebar": "#F6F3EF", "card": "#FAF8F5", "surface": "#EAE4DC", "text": "#453A32",
    "text2": "#857B72", "border": "#E8E1D9", "primary": "#705D50", "hover": "#59483D",
    "success": "#DCE5D9", "error": "#F2DEDA", "success_text": "#4F6B4A", "error_text": "#A5483B",
    "warn": "#F5E8CF", "warn_text": "#8A6A2B", "input": "#FFFFFF", "selection": "#F1E9DF",
}
THEMES: dict[str, dict[str, str]] = {
    "Light (Warm)": dict(BASE),
    "Light (Sand)": {**BASE, "bg": "#FDFBF8", "sidebar": "#F1EBE3", "card": "#F7F2EB", "surface": "#E6DDD2",
                     "border": "#E2D8CC", "input": "#FFFDFB", "selection": "#EDE2D5"},
}
FONT_SIZES = {"Small": 12, "Medium": 13, "Large": 15}
DEFAULT_THEME = "Light (Warm)"


def palette(theme: str) -> dict[str, str]:
    return THEMES.get(theme, THEMES[DEFAULT_THEME])


def build_stylesheet(theme: str = DEFAULT_THEME, font_size: str = "Medium") -> str:
    qss = (STYLES_DIR / "theme.qss").read_text(encoding="utf-8")
    fs = FONT_SIZES.get(font_size, 13)
    tokens = {
        **palette(theme), "fs": str(fs), "fs_s": str(fs - 1), "fs_m": str(fs + 2), "fs_l": str(fs + 4),
        "fs_xl": str(fs + 11), "assets": ASSETS_DIR.as_posix(),
    }
    for key, value in tokens.items():
        qss = qss.replace(f"@{key}@", value)
    return qss


def apply_theme(app: QApplication, theme: str, font_size: str) -> None:
    app.setStyleSheet(build_stylesheet(theme, font_size))
