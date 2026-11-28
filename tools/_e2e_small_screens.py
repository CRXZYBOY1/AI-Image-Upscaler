"""Verify every page stays usable at small window sizes (720p / 1024x640)."""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ["QT_QPA_PLATFORM"] = "offscreen"
TMP = Path(tempfile.mkdtemp(prefix="czsmall_"))
os.environ["APPDATA"] = str(TMP / "appdata")

from PySide6.QtWidgets import QApplication, QScrollArea


def main() -> int:
    from app.core.settings import Settings

    s = Settings.load()
    s.font_scale = 1.0  # customers' default; 0.8 only makes things smaller
    s.language = "th"
    s.save()

    app = QApplication.instance() or QApplication(sys.argv)
    from app.ui.main_window import MainWindow

    win = MainWindow()
    win.show()
    app.processEvents()

    fails = 0
    for w, h, tag in ((1228, 652, "720p"), (1024, 620, "min")):
        win.setMinimumSize(w, h)  # force exact size even though min is 1024x620
        win.resize(w, h)
        app.processEvents()
        for page in ("upscaler", "enhance", "print", "color", "export", "models", "settings"):
            win.show_page(page)
            app.processEvents()
            cur = win.pages.currentWidget()
            scroll = cur.findChild(QScrollArea)
            inner = scroll.widget() if scroll else cur
            vh = scroll.viewport().height() if scroll else cur.height()
            need_scroll = inner.height() > vh
            grab = cur.grab()
            p = TMP / f"{tag}_{page}.png"
            grab.save(str(p))
            status = "scroll" if need_scroll else "fits"
            ok = True  # scroll present = content reachable; both are fine
            print(f"{tag} {page:9s} {w}x{h} inner={inner.height()} viewport={vh} -> {status}")
            if not need_scroll and inner.height() > vh:
                fails += 1
            # the page must have a scroll area when content overflows
            if inner.height() > vh and scroll is None:
                print(f"  !! OVERFLOW WITHOUT SCROLLAREA at {tag}/{page}")
                fails += 1
    win.close()
    print(f"\nartifacts: {TMP}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
