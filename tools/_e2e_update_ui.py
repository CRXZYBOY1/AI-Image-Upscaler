"""Sanity: update button renders in settings; manual check fails politely."""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ["QT_QPA_PLATFORM"] = "offscreen"
TMP = Path(tempfile.mkdtemp(prefix="czupd_"))
os.environ["APPDATA"] = str(TMP / "appdata")

from PySide6.QtWidgets import QApplication


def main() -> int:
    from app.core.settings import Settings

    s = Settings.load()
    s.language = "th"
    s.auto_update_check = True  # startup check must fire (and fail silently)
    s.save()

    app = QApplication.instance() or QApplication(sys.argv)
    from app.ui.main_window import MainWindow

    win = MainWindow()
    win.show()
    app.processEvents()
    win.show_page("settings")
    app.processEvents()

    ok = True
    txt = win.update_now_btn.text()
    print("button:", txt)
    ok &= bool(txt)

    # startup check was scheduled at 3.5s — flush timers manually
    win._auto_update_check()
    for _ in range(120):  # up to ~6 s for the network timeout
        app.processEvents()
        if win._update_worker is not None and not win._update_worker.isRunning():
            break
        import time

        time.sleep(0.05)
    app.processEvents()
    print("startup fail msg:", win.update_msg.text() or "(silent — correct)")

    win._check_updates_manual()
    for _ in range(200):
        app.processEvents()
        if win._update_worker is not None and not win._update_worker.isRunning():
            break
        import time

        time.sleep(0.05)
    app.processEvents()
    msg = win.update_msg.text()
    print("manual fail msg:", msg)
    ok &= ("ไม่สำเร็จ" in msg or "failed" in msg.lower()) and win._update_worker is not None

    # buttons don't break the page layout
    from PySide6.QtWidgets import QScrollArea

    cur = win.pages.currentWidget()
    print("scroll area present:", cur.findChild(QScrollArea) is not None)
    win.close()
    print("RESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
