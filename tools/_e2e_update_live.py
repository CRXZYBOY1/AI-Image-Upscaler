"""Full auto-update flow against the LIVE GitHub manifest (9.9.9 test).

Real network, real 1.9GB installer download, real sha256 verification —
only the final "run installer" step is captured instead of executed
(silent install of this exact installer was already proven on this machine).
"""
from __future__ import annotations

import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ["QT_QPA_PLATFORM"] = "offscreen"
TMP = Path(tempfile.mkdtemp(prefix="czupd_e2e_"))
os.environ["APPDATA"] = str(TMP / "appdata")

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication


def main() -> int:
    from app.core.settings import Settings

    s = Settings.load()
    # the released app carries the baked-in URL; emulate it here
    s.update_manifest_url = "https://raw.githubusercontent.com/CRXZYBOY1/AI-Image-Upscaler/main/update.json"
    s.auto_update_check = True
    s.save()

    app = QApplication.instance() or QApplication(sys.argv)
    from app.ui.main_window import MainWindow

    win = MainWindow()
    win.show()

    captured = {}

    # replace the modal dialog with the same downstream call it makes
    orig_dialog = win._show_update_dialog

    def fake_dialog(info):
        captured["found"] = info.version
        win._start_update_download(info)

    win._show_update_dialog = fake_dialog

    # capture instead of spawning the installer + closing the app
    def fake_launch(path):
        captured["installer"] = str(path)
        captured["size"] = Path(path).stat().st_size
        captured["t"] = time.time()
        app.quit()

    win._launch_update = fake_launch

    # trigger the same startup check the app does at 3.5 s
    QTimer.singleShot(500, win._auto_update_check)

    deadline = time.time() + 900  # 15 min: real 1.9GB download on this line
    t0 = time.time()
    last_log = 0.0
    while time.time() < deadline:
        app.processEvents()
        if "installer" in captured:
            break
        if win._update_dl_worker is not None and win._update_dl_worker.isRunning():
            if time.time() - last_log > 20:
                last_log = time.time()
                print(f"  downloading… {time.time() - t0:.0f}s", flush=True)
        if time.time() - t0 > 30 and "found" not in captured and win._update_worker is not None and not win._update_worker.isRunning():
            print("check finished without finding an update — manifest stale?")
            break
        time.sleep(0.02)

    win.close()
    print("found version:", captured.get("found"))
    if "installer" in captured:
        print("installer:", captured["installer"])
        print("size:", f"{captured['size']:,} bytes")
        print("download wall time:", f"{captured['t'] - t0:.0f}s")
    print("RESULT:", "PASS" if captured.get("found") == "9.9.9" and "installer" in captured else "FAIL")

    # clean the 1.9GB temp download
    if "installer" in captured:
        Path(captured["installer"]).unlink(missing_ok=True)
        Path(str(captured["installer"]) + ".part").unlink(missing_ok=True)
    return 0 if captured.get("found") == "9.9.9" and "installer" in captured else 1


if __name__ == "__main__":
    sys.exit(main())
