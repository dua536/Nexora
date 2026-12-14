"""Generates the SVG icon set, logo, illustrations and the Windows .ico file.

Run:  python tools/generate_assets.py
Icons are minimal line icons (24x24, stroke based, ``currentColor`` is replaced at load time).
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ICONS = ROOT / "assets" / "icons"
IMAGES = ROOT / "assets" / "images"

ICON_BODIES: dict[str, str] = {
    "dashboard": '<rect x="3" y="3" width="7" height="9" rx="1.5"/><rect x="14" y="3" width="7" height="5" rx="1.5"/><rect x="14" y="12" width="7" height="9" rx="1.5"/><rect x="3" y="16" width="7" height="5" rx="1.5"/>',
    "automations": '<polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/>',
    "organizer": '<path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"/>',
    "renamer": '<path d="M12 20h9"/><path d="M16.5 3.5a2.121 2.121 0 0 1 3 3L7 19l-4 1 1-4L16.5 3.5z"/>',
    "rules": '<circle cx="18" cy="5" r="3"/><circle cx="6" cy="12" r="3"/><circle cx="18" cy="19" r="3"/><line x1="8.59" y1="13.51" x2="15.42" y2="17.49"/><line x1="15.41" y1="6.51" x2="8.59" y2="10.49"/>',
    "monitor": '<path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/><circle cx="12" cy="12" r="3"/>',
    "scheduler": '<rect x="3" y="4" width="18" height="18" rx="2" ry="2"/><line x1="16" y1="2" x2="16" y2="6"/><line x1="8" y1="2" x2="8" y2="6"/><line x1="3" y1="10" x2="21" y2="10"/>',
    "backup": '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/><polyline points="9 12 11 14 15 10"/>',
    "history": '<circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/>',
    "clock": '<circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/>',
    "ai": '<path d="M12 3l1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9z"/><path d="M19 15l.8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8z"/>',
    "settings": '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1 0 2.83 2 2 0 0 1-2.83 0l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-2 2 2 2 0 0 1-2-2v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83 0 2 2 0 0 1 0-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1-2-2 2 2 0 0 1 2-2h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 0-2.83 2 2 0 0 1 2.83 0l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 2-2 2 2 0 0 1 2 2v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 0 2 2 0 0 1 0 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 2 2 2 2 0 0 1-2 2h-.09a1.65 1.65 0 0 0-1.51 1z"/>',
    "search": '<circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/>',
    "bell": '<path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9"/><path d="M13.73 21a2 2 0 0 1-3.46 0"/>',
    "check-circle": '<path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"/><polyline points="22 4 12 14.01 9 11.01"/>',
    "alert-circle": '<circle cx="12" cy="12" r="10"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/>',
    "info": '<circle cx="12" cy="12" r="10"/><line x1="12" y1="16" x2="12" y2="12"/><line x1="12" y1="8" x2="12.01" y2="8"/>',
    "layers": '<polygon points="12 2 2 7 12 12 22 7 12 2"/><polyline points="2 17 12 22 22 17"/><polyline points="2 12 12 17 22 12"/>',
    "flag": '<path d="M4 15s1-1 4-1 5 2 8 2 4-1 4-1V3s-1 1-4 1-5-2-8-2-4 1-4 1z"/><line x1="4" y1="22" x2="4" y2="15"/>',
    "database": '<ellipse cx="12" cy="5" rx="9" ry="3"/><path d="M21 12c0 1.66-4 3-9 3s-9-1.34-9-3"/><path d="M3 5v14c0 1.66 4 3 9 3s9-1.34 9-3V5"/>',
    "plus": '<line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/>',
    "trash": '<polyline points="3 6 5 6 21 6"/><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/>',
    "edit": '<path d="M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7"/><path d="M18.5 2.5a2.121 2.121 0 0 1 3 3L12 15l-4 1 1-4 9.5-9.5z"/>',
    "play": '<polygon points="6 3 20 12 6 21 6 3"/>',
    "pause": '<rect x="6" y="4" width="4" height="16"/><rect x="14" y="4" width="4" height="16"/>',
    "stop": '<rect x="5" y="5" width="14" height="14" rx="2"/>',
    "refresh": '<polyline points="23 4 23 10 17 10"/><path d="M20.49 15a9 9 0 1 1-2.12-9.36L23 10"/>',
    "undo": '<polyline points="1 4 1 10 7 10"/><path d="M3.51 15a9 9 0 1 0 2.13-9.36L1 10"/>',
    "file": '<path d="M13 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9z"/><polyline points="13 2 13 9 20 9"/>',
    "file-text": '<path d="M13 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9z"/><polyline points="13 2 13 9 20 9"/><line x1="16" y1="13" x2="8" y2="13"/><line x1="16" y1="17" x2="8" y2="17"/>',
    "image": '<rect x="3" y="3" width="18" height="18" rx="2" ry="2"/><circle cx="8.5" cy="8.5" r="1.5"/><polyline points="21 15 16 10 5 21"/>',
    "music": '<path d="M9 18V5l12-2v13"/><circle cx="6" cy="18" r="3"/><circle cx="18" cy="16" r="3"/>',
    "video": '<polygon points="23 7 16 12 23 17 23 7"/><rect x="1" y="5" width="15" height="14" rx="2" ry="2"/>',
    "archive": '<polyline points="21 8 21 21 3 21 3 8"/><rect x="1" y="3" width="22" height="5"/><line x1="10" y1="12" x2="14" y2="12"/>',
    "grid": '<rect x="3" y="3" width="18" height="18" rx="2"/><line x1="3" y1="9" x2="21" y2="9"/><line x1="3" y1="15" x2="21" y2="15"/><line x1="9" y1="3" x2="9" y2="21"/><line x1="15" y1="3" x2="15" y2="21"/>',
    "chevron-right": '<polyline points="9 18 15 12 9 6"/>',
    "chevron-down": '<polyline points="6 9 12 15 18 9"/>',
    "arrow-right": '<line x1="5" y1="12" x2="19" y2="12"/><polyline points="12 5 19 12 12 19"/>',
    "arrow-left": '<line x1="19" y1="12" x2="5" y2="12"/><polyline points="12 19 5 12 12 5"/>',
    "send": '<line x1="22" y1="2" x2="11" y2="13"/><polygon points="22 2 15 22 11 13 2 9 22 2"/>',
    "x": '<line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/>',
    "check": '<polyline points="20 6 9 17 4 12"/>',
    "filter": '<polygon points="22 3 2 3 10 12.46 10 19 14 21 14 12.46 22 3"/>',
    "activity": '<polyline points="22 12 18 12 15 21 9 3 6 12 2 12"/>',
    "folder-open": '<path d="M5 19a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2h4l2 2h7a2 2 0 0 1 2 2v1"/><path d="M3 19l3-8a2 2 0 0 1 1.9-1.3H21a1 1 0 0 1 1 1.3l-2.6 6.7A2 2 0 0 1 17.5 19z"/>',
    "download": '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/>',
    "hard-drive": '<line x1="22" y1="12" x2="2" y2="12"/><path d="M5.45 5.11L2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z"/><line x1="6" y1="16" x2="6.01" y2="16"/><line x1="10" y1="16" x2="10.01" y2="16"/>',
    "user": '<path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/>',
    "list": '<line x1="8" y1="6" x2="21" y2="6"/><line x1="8" y1="12" x2="21" y2="12"/><line x1="8" y1="18" x2="21" y2="18"/><line x1="3" y1="6" x2="3.01" y2="6"/><line x1="3" y1="12" x2="3.01" y2="12"/><line x1="3" y1="18" x2="3.01" y2="18"/>',
    "zap-off": '<polyline points="12.41 6.75 13 2 10.57 4.92"/><polyline points="18.57 12.91 21 10 15.66 10"/><polyline points="8 8 3 14 12 14 11 22 16 16"/><line x1="1" y1="1" x2="23" y2="23"/>',
}

LOGO = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
<path d="M10 54 L32 8 L54 54" fill="none" stroke="#705D50" stroke-width="8" stroke-linecap="round" stroke-linejoin="round"/>
<path d="M20 42 Q32 30 46 40" fill="none" stroke="#D9B79A" stroke-width="5" stroke-linecap="round"/>
<path d="M51 9l2 4.6L57.6 15.6 53 17.6 51 22.2 49 17.6 44.4 15.6 49 13.6z" fill="#E3B58A"/></svg>"""

ROBOT = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 240 260">
<ellipse cx="120" cy="244" rx="64" ry="8" fill="#E8DDD0"/>
<path d="M30 190 Q10 140 36 110 Q40 150 62 170z" fill="#DCE5D9"/><path d="M212 170 Q238 130 214 96 Q202 132 190 160z" fill="#DCE5D9"/>
<line x1="120" y1="30" x2="120" y2="52" stroke="#857B72" stroke-width="5" stroke-linecap="round"/>
<circle cx="120" cy="26" r="9" fill="#E3B58A"/>
<rect x="66" y="50" width="108" height="86" rx="34" fill="#FAF8F5" stroke="#E8E1D9" stroke-width="3"/>
<rect x="80" y="64" width="80" height="56" rx="24" fill="#3B312A"/>
<ellipse cx="102" cy="92" rx="7" ry="9" fill="#F2C48D"/><ellipse cx="138" cy="92" rx="7" ry="9" fill="#F2C48D"/>
<path d="M110 106 Q120 114 130 106" fill="none" stroke="#F2C48D" stroke-width="4" stroke-linecap="round"/>
<circle cx="64" cy="94" r="9" fill="#EAE4DC"/><circle cx="176" cy="94" r="9" fill="#EAE4DC"/>
<rect x="82" y="138" width="76" height="70" rx="28" fill="#FAF8F5" stroke="#E8E1D9" stroke-width="3"/>
<rect x="104" y="154" width="32" height="32" rx="9" fill="#E3B58A"/>
<path d="M112 178 L120 160 L128 178 M115 173 H125" fill="none" stroke="#FFFFFF" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/>
<path d="M82 156 Q56 150 50 128" fill="none" stroke="#FAF8F5" stroke-width="14" stroke-linecap="round"/>
<path d="M158 156 Q184 150 190 128" fill="none" stroke="#FAF8F5" stroke-width="14" stroke-linecap="round"/>
<path d="M200 56l3 7 7 3-7 3-3 7-3-7-7-3 7-3z" fill="#E3B58A"/><path d="M36 70l2 5 5 2-5 2-2 5-2-5-5-2 5-2z" fill="#D9B79A"/></svg>"""

FOLDER = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 240 200">
<ellipse cx="120" cy="184" rx="80" ry="9" fill="#E8DDD0"/>
<path d="M28 150 Q8 110 34 84 Q38 120 60 138z" fill="#DCE5D9"/><path d="M214 150 Q236 116 212 84 Q200 118 190 144z" fill="#DCE5D9"/>
<g transform="rotate(-10 80 46)"><rect x="52" y="14" width="56" height="64" rx="10" fill="#FFFFFF" stroke="#E8E1D9" stroke-width="3"/><circle cx="68" cy="34" r="6" fill="#D9B79A"/><path d="M58 66 L74 48 L86 60 L96 52 L104 66z" fill="#C9B79F"/></g>
<g transform="rotate(8 150 40)"><rect x="124" y="8" width="56" height="64" rx="10" fill="#FFFFFF" stroke="#E8E1D9" stroke-width="3"/><path d="M142 50 V28 L162 24 V46" fill="none" stroke="#705D50" stroke-width="5" stroke-linecap="round"/><circle cx="139" cy="50" r="6" fill="#705D50"/><circle cx="159" cy="46" r="6" fill="#705D50"/></g>
<path d="M36 90 H92 L102 104 H204 Q214 104 214 114 V164 Q214 176 202 176 H48 Q36 176 36 164z" fill="#E3C9A5"/>
<path d="M36 112 H214 V164 Q214 176 202 176 H48 Q36 176 36 164z" fill="#F0D9B8"/></svg>"""

LAPTOP = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 240 150">
<ellipse cx="120" cy="136" rx="86" ry="8" fill="#E8DDD0"/>
<path d="M200 130 Q226 100 210 60 Q196 96 188 118z" fill="#DCE5D9"/>
<rect x="56" y="22" width="128" height="86" rx="10" fill="#FAF8F5" stroke="#D8CFC4" stroke-width="3"/>
<rect x="64" y="30" width="112" height="70" rx="6" fill="#F6F3EF"/>
<path d="M100 82 L120 40 L140 82" fill="none" stroke="#705D50" stroke-width="7" stroke-linecap="round" stroke-linejoin="round"/>
<path d="M108 70 Q120 62 132 70" fill="none" stroke="#D9B79A" stroke-width="4" stroke-linecap="round"/>
<path d="M38 112 H202 L190 126 Q188 128 184 128 H56 Q52 128 50 126z" fill="#E3DAD0" stroke="#D8CFC4" stroke-width="3" stroke-linejoin="round"/></svg>"""

DOCGEAR = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 180">
<ellipse cx="100" cy="166" rx="64" ry="8" fill="#E8DDD0"/>
<path d="M22 140 Q4 108 28 82 Q32 114 52 130z" fill="#DCE5D9"/>
<path d="M52 12 H116 L150 46 V148 Q150 156 142 156 H60 Q52 156 52 148z" fill="#FFFFFF" stroke="#E8E1D9" stroke-width="3"/>
<path d="M116 12 V46 H150" fill="#F6F3EF" stroke="#E8E1D9" stroke-width="3" stroke-linejoin="round"/>
<g stroke="#D9B79A" stroke-width="5" stroke-linecap="round"><line x1="70" y1="66" x2="100" y2="66"/><line x1="70" y1="84" x2="130" y2="84"/><line x1="70" y1="102" x2="112" y2="102"/></g>
<circle cx="140" cy="128" r="28" fill="#705D50"/><circle cx="140" cy="128" r="10" fill="#FAF8F5"/>
<g fill="#705D50"><rect x="136" y="92" width="8" height="12" rx="2"/><rect x="136" y="152" width="8" height="12" rx="2"/><rect x="104" y="124" width="12" height="8" rx="2"/><rect x="164" y="124" width="12" height="8" rx="2"/></g></svg>"""

WHITE_CHECK = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#FFFFFF" stroke-width="3.2" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg>'


def svg_icon(body: str) -> str:
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        f'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">{body}</svg>\n'
    )


def main() -> None:
    ICONS.mkdir(parents=True, exist_ok=True)
    IMAGES.mkdir(parents=True, exist_ok=True)
    for name, body in ICON_BODIES.items():
        (ICONS / f"{name}.svg").write_text(svg_icon(body), encoding="utf-8")
    (ICONS / "check-white.svg").write_text(WHITE_CHECK, encoding="utf-8")
    (ICONS / "chevron-down-muted.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#857B72" stroke-width="2.4" '
        'stroke-linecap="round" stroke-linejoin="round"><polyline points="6 9 12 15 18 9"/></svg>\n', encoding="utf-8")
    for name, content in {"logo": LOGO, "robot": ROBOT, "folder": FOLDER, "laptop": LAPTOP, "docgear": DOCGEAR}.items():
        (IMAGES / f"{name}.svg").write_text(content, encoding="utf-8")
    print(f"Wrote {len(ICON_BODIES) + 1} icons and 5 images")

    # Windows icon (needs Qt; skipped silently if unavailable)
    try:
        sys.path.insert(0, str(ROOT))
        from PySide6.QtCore import QRectF, Qt
        from PySide6.QtGui import QGuiApplication, QImage, QPainter
        from PySide6.QtSvg import QSvgRenderer

        QGuiApplication.instance() or QGuiApplication([])
        renderer = QSvgRenderer(str(IMAGES / "logo.svg"))
        img = QImage(256, 256, QImage.Format.Format_ARGB32)
        img.fill(Qt.GlobalColor.transparent)
        painter = QPainter(img)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        renderer.render(painter, QRectF(16, 16, 224, 224))
        painter.end()
        img.save(str(IMAGES / "autopilot.png"))
        ok = img.save(str(IMAGES / "autopilot.ico"))
        print("Wrote autopilot.ico" if ok else "Could not write .ico (Qt ICO plugin missing)")
    except Exception as exc:  # pragma: no cover
        print("Skipped .ico generation:", exc)


if __name__ == "__main__":
    main()
