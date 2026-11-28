"""Application entry point."""
from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main():
    from app.core.constants import APP_ICON, APP_NAME, APP_VERSION, ORG_NAME
    from app.core.logging_setup import setup_logging

    # headless diagnostics:  CZUpscaler.exe --self-test  (no GUI, exits with
    # the number of failing models) — lets a shop machine report exactly which
    # model breaks and why, instead of a bare "model load failed" on screen
    if "--self-test" in sys.argv:
        setup_logging()
        from app.diagnostics.self_test import run_self_test

        sys.exit(run_self_test())

    logfile = setup_logging()
    log = logging.getLogger(__name__)
    log.info("%s %s starting (log: %s)", APP_NAME, APP_VERSION, logfile)

    from PySide6.QtGui import QFont, QIcon
    from PySide6.QtWidgets import QApplication

    # optional sharper rendering: rasterize the whole UI at a higher pixel
    # density (the same mechanism as Windows' 125% scaling, but app-local).
    # Must be set before QApplication exists; JSON load needs no Qt.
    from app.core.settings import Settings

    rs = float(Settings.load().render_scale or 1.0)
    if rs > 1.0:
        os.environ["QT_SCALE_FACTOR"] = str(rs)

    # taskbar icon groups under our own id instead of python.exe
    if sys.platform == "win32":
        import ctypes

        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("CZ.UPSCALER.1")
        except Exception:
            pass

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)
    app.setOrganizationName(ORG_NAME)
    if APP_ICON.exists():
        app.setWindowIcon(QIcon(str(APP_ICON)))

    # bundled LINE Seed Sans TH — register before any widget paints
    from app.ui.theme import load_app_fonts

    fam = load_app_fonts()
    font = QFont(fam, 9)
    font.setStyleHint(QFont.SansSerif)
    # vertical hinting keeps baselines aligned while leaving curves smooth —
    # LINE Seed's own TrueType instructions "chew" Thai curves at small px
    # sizes under full hinting (ragged edges on the dark theme)
    font.setHintingPreference(QFont.PreferVerticalHinting)
    app.setFont(font)

    # splash first — torch import takes ~10-15 s and nobody should stare at
    # an empty desktop; the preload runs on a thread so the splash animates
    from app.core.i18n import t
    from app.ui.splash import SplashScreen, preload_torch_blocking

    splash = SplashScreen()
    splash.set_version_text(f"v{APP_VERSION}  ·  CZPrint")
    splash.show()
    app.processEvents()

    splash.set_status(t("splash_loading_ai"))
    preload_torch_blocking(app)
    splash.set_status(t("splash_ready"))

    from app.ui.main_window import MainWindow

    win = MainWindow()
    win.show()
    splash.finish()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
