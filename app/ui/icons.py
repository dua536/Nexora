"""SVG icon loading with on-the-fly colouring."""

from __future__ import annotations

from functools import lru_cache

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

from ..config import ICONS_DIR, IMAGES_DIR


@lru_cache(maxsize=512)
def _svg_bytes(path: str, color: str | None) -> bytes:
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    if color:
        text = text.replace("currentColor", color)
    return text.encode("utf-8")


def render_svg(path: str, size_w: int, size_h: int, color: str | None = None, scale: float = 2.0) -> QPixmap:
    renderer = QSvgRenderer(QByteArray(_svg_bytes(path, color)))
    pm = QPixmap(int(size_w * scale), int(size_h * scale))
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(p, QRectF(0, 0, pm.width(), pm.height()))
    p.end()
    pm.setDevicePixelRatio(scale)
    return pm


@lru_cache(maxsize=512)
def pixmap(name: str, color: str = "#705D50", size: int = 20) -> QPixmap:
    return render_svg(str(ICONS_DIR / f"{name}.svg"), size, size, color)


def icon(name: str, color: str = "#705D50", size: int = 20) -> QIcon:
    return QIcon(pixmap(name, color, size))


def image_pixmap(name: str, height: int) -> QPixmap:
    """Illustration from assets/images, scaled to ``height`` keeping the aspect ratio."""
    path = str(IMAGES_DIR / f"{name}.svg")
    r = QSvgRenderer(path)
    size = r.defaultSize()
    width = max(1, round(height * size.width() / max(1, size.height())))
    return render_svg(path, width, height)
