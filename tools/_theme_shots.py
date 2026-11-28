"""Render the main pages offscreen to PNG for visual review.

  .venv/Scripts/python.exe tools/_theme_shots.py
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, ".")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["APPDATA"] = tempfile.mkdtemp(prefix="cz_shots_")

import numpy as np

from PySide6.QtWidgets import QApplication

from app.core import i18n
from app.core.presets import BY_KEY
from app.ui.main_window import MainWindow

OUT = Path("build/_theme")
OUT.mkdir(parents=True, exist_ok=True)


def main():
    i18n.set_language("th")
    app = QApplication.instance() or QApplication([])
    win = MainWindow()
    win.resize(1600, 1000)

    # synthetic "sticker on a dark background" so the canvas has content
    rng = np.random.default_rng(4)
    img = np.full((640, 960, 3), 210, np.uint8)
    img[120:520, 180:780] = (30, 30, 30)
    img[140:500, 200:760] = rng.integers(180, 250, (360, 560, 3), dtype=np.uint8)
    win.state.doc.original = img
    win.state.doc.result = img.copy()
    win.state.doc.path = "sticker_job.png"
    win.state.doc.name = "sticker_job.png"
    win.state.doc.src_dpi = 300.0
    win._suggest_preset()
    win._refresh_canvas()
    win.apply_preset("sign")
    app.processEvents()

    for page in ("upscaler", "print", "export", "color", "settings", "models"):
        win.show_page(page)
        app.processEvents()
        pm = win.grab()
        p = OUT / f"{page}.png"
        pm.save(str(p))
        print("saved", p, pm.width(), "x", pm.height())

    # splash
    try:
        from app.ui.splash import SplashScreen

        sp = SplashScreen()
        sp.set_status("กำลังโหลดโมเดล AI…")
        sp.set_version_text("v1.1.2")
        app.processEvents()
        p = OUT / "splash.png"
        sp.grab().save(str(p))
        print("saved", p)
        sp.close()
    except Exception as e:
        print("splash skipped:", e)

    # history preview popup
    try:
        from PIL import Image as PILImage

        from app.ui.widgets import HistoryPreviewDialog

        tmp = OUT / "job_demo.png"
        PILImage.fromarray(img).save(tmp)
        dlg = HistoryPreviewDialog(str(tmp), parent=win)
        dlg.resize(760, 600)
        app.processEvents()
        dlg.grab().save(str(OUT / "history_popup.png"))
        print("saved", OUT / "history_popup.png")
        dlg.close()
    except Exception as e:
        print("history popup skipped:", e)

    win.close()


if __name__ == "__main__":
    main()
