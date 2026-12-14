"""NEXORA - entry point."""

from __future__ import annotations

import sys
import traceback


def main() -> int:
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication, QMessageBox

    from app.config import APP_NAME, AppPaths, load_environment
    from app.context import AppContext, setup_logging

    load_environment()
    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName("AutoPilotPro")

    try:
        paths = AppPaths.create()
        setup_logging(paths)
        ctx = AppContext(paths)
    except Exception as exc:  # database cannot be opened, etc.
        QMessageBox.critical(None, APP_NAME, f"NEXORA could not start:\n\n{exc}")
        return 1

    from app.ui.main_window import MainWindow

    def excepthook(exc_type, exc, tb):
        import logging
        logging.getLogger("autopilot").error("Unhandled error", exc_info=(exc_type, exc, tb))
        QMessageBox.warning(None, APP_NAME, f"Something went wrong, but the app keeps running:\n\n{exc}\n\n" + "".join(traceback.format_exception_only(exc_type, exc)))

    sys.excepthook = excepthook
    window = MainWindow(ctx)
    ctx.start()
    window.show()
    window.navigate("dashboard")
    if "--selftest" in sys.argv:
        return selftest(app, window, ctx)
    return app.exec()


def selftest(app, window, ctx) -> int:
    """Visit every page and verify bundled assets load. Used to verify packaged builds."""
    from app.config import ICONS_DIR, IMAGES_DIR
    from app.ui import icons

    problems = []
    for name in ("dashboard", "organizer", "ai", "settings"):
        if icons.pixmap(name, "#705D50", 20).isNull():
            problems.append(f"icon {name} failed to load")
    for name in ("logo", "robot", "folder", "laptop", "docgear"):
        if icons.image_pixmap(name, 40).isNull():
            problems.append(f"image {name} failed to load")
    if not ICONS_DIR.exists() or not IMAGES_DIR.exists():
        problems.append("assets folder missing")
    for key in window.pages:
        window.navigate(key)
        app.processEvents()
    if not ctx.db.check():
        problems.append("database unavailable")
    ctx.shutdown()
    print("SELFTEST FAILED: " + "; ".join(problems) if problems else f"SELFTEST OK: {len(window.pages)} pages, assets and database working")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
