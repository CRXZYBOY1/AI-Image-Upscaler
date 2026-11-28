"""UI preview — no torch, no models, no AI.

Use this while iterating on the interface; it starts in about a second
instead of the ~15s the real app needs to import torch.

Usage:
    .venv\\Scripts\\python.exe dev_preview.py [page] [image]

    page:   upscaler | enhance | print | color | export | models | settings
    image:  any image file to load into the canvas (optional)

The canvas shows the original only — no upscaling is performed, and nothing
here produces output the real app would call a result.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

# optional sharper rendering — same as the real app (before QApplication)
from app.core.settings import Settings

_rs = float(Settings.load().render_scale or 1.0)
if _rs > 1.0:
    os.environ["QT_SCALE_FACTOR"] = str(_rs)

# ---------------------------------------------------------------- stubs
# hardware.detect() imports torch (~10s). Replace it before anything that
# calls it is imported, in both modules that bind the name.
import app.core.hardware as hardware


class _FakeResources:
    cuda_available = False
    gpus = []
    total_ram_mb = 32000
    free_ram_mb = 12000
    free_disk_mb = 200000
    torch_device = "cpu"


hardware.detect = lambda: _FakeResources()

import app.core.state as state_module

state_module.detect = hardware.detect

# ---------------------------------------------------------------- launch
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from app.core.constants import APP_ICON
from app.ui.main_window import MainWindow

PAGES = ("upscaler", "history", "enhance", "print", "color", "export", "models", "settings")


def main() -> int:
    page = sys.argv[1] if len(sys.argv) > 1 else "upscaler"
    image = sys.argv[2] if len(sys.argv) > 2 else None

    # taskbar icon groups under our own id instead of python.exe
    if sys.platform == "win32":
        import ctypes

        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("CZ.UPSCALER.1")
        except Exception:
            pass

    app = QApplication(sys.argv)
    if APP_ICON.exists():
        app.setWindowIcon(QIcon(str(APP_ICON)))

    # same bundled font as the real app (with full hinting for crisp text)
    from PySide6.QtGui import QFont

    from app.ui.theme import load_app_fonts

    fam = load_app_fonts()
    f = QFont(fam, 9)
    f.setHintingPreference(QFont.PreferVerticalHinting)
    app.setFont(f)

    # same splash as the real app (short here — no torch to load)
    from app.core.i18n import t
    from app.ui.splash import SplashScreen

    splash = SplashScreen()
    splash.set_version_text(f"v1.0.0  ·  CZPrint  ·  dev preview")
    splash.show()
    app.processEvents()
    splash.set_status(t("splash_ready"))

    win = MainWindow()

    if image:
        win.open_file(image)
    # no auto-loaded sample — the app starts on an empty canvas on purpose;
    # add an image with "＋ เพิ่มรูปภาพ" or drag & drop

    win.show_page(page if page in PAGES else "upscaler")
    win.show()
    splash.finish()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
