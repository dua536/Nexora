# PyInstaller spec - build with:  pyinstaller AutoPilotPro.spec --noconfirm
# Produces dist/AutoPilotPro/AutoPilotPro.exe on Windows.
import sys
from PyInstaller.utils.hooks import collect_submodules

block_cipher = None
icon = "assets/images/autopilot.ico" if sys.platform == "win32" else None

hiddenimports = (
    collect_submodules("keyring.backends")
    + collect_submodules("apscheduler")
    + ["tzlocal", "PySide6.QtSvg", "sqlalchemy.dialects.sqlite", "groq", "watchdog.observers"]
)
if sys.platform == "win32":
    hiddenimports += ["win32timezone"]

a = Analysis(
    ["main.py"],
    pathex=["."],
    binaries=[],
    datas=[("assets", "assets"), ("app/styles", "app/styles"), (".env.example", ".")],
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=["PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.Qt3DCore", "PySide6.QtQuick",
              "PySide6.QtQml", "PySide6.QtMultimedia", "PySide6.QtCharts", "PySide6.QtDataVisualization",
              "PySide6.QtPdf", "tkinter", "pytest"],
    noarchive=False,
    cipher=block_cipher,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="AutoPilotPro",
    debug=False,
    strip=False,
    upx=False,
    console=False,          # no console window
    icon=icon,
)
coll = COLLECT(exe, a.binaries, a.zipfiles, a.datas, strip=False, upx=False, name="AutoPilotPro")
