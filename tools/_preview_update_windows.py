"""Render preview shots of the three update-flow windows with real fonts."""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ["QT_QPA_PLATFORM"] = "offscreen"
TMP = Path(tempfile.mkdtemp(prefix="czpreview_"))
os.environ["APPDATA"] = str(TMP / "appdata")

from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtWidgets import QApplication, QMessageBox

app = QApplication.instance() or QApplication(sys.argv)

# real bundled Thai font — offscreen has no system fonts of its own
for f in (ROOT / "assets" / "fonts").glob("*.ttf"):
    QFontDatabase.addApplicationFont(str(f))
QFontDatabase.addApplicationFont("C:/Windows/Fonts/seguiemj.ttf")  # color emoji
from app.ui.theme import FONT_FAMILY

app.setFont(QFont(FONT_FAMILY, 10))

OUT = Path(r'C:/Users/CRXZY/.zcode/v2/visualizations/caae0ccfa38402cdd6322b52c2d40f31ba10cc89924573964150d89d9cfe3c93')


def grab(w, name):
    w.show()
    app.processEvents()
    w.grab().save(str(OUT / name))
    w.close()
    print("saved", name)


# 1) update-available card
from app.ui.widgets import UpdateDialog

dlg = UpdateDialog(
    "1.1.0",
    "• เพิ่มโมเดลความคมชัดใหม่ 2 ตัว (SwinIR / Nomos8k DAT)\n• แก้การส่งออก TIFF 16-bit ให้รองรับงานพิมพ์\n• หน้าต่างโปรแกรมรองรับจอทุกขนาด 720p–4K",
)
dlg.resize(dlg.sizeHint())
grab(dlg, "1_update_card.png")

# 2) progress dialog — real code with a no-network worker
from app.workers import workers as workers_mod
from app.core.settings import Settings
from app.core.updates import UpdateInfo

info = UpdateInfo(version="1.1.0", url="https://example/setup.exe", notes_th="x")

from app.workers.workers import UpdateDownloadWorker as _RealWorker

_RealWorker.run = lambda self: None  # keep signals, skip the network
workers_mod.UpdateDownloadWorker = _RealWorker
from app.ui.main_window import MainWindow

win = MainWindow()
win.show()
app.processEvents()
win._start_update_download(info)
win._on_update_dl_progress(int(2003358141 * 0.42), 2003358141)
app.processEvents()
win._update_progress.grab().save(str(OUT / "2_progress.png"))
win._update_progress.close()
print("saved 2_progress.png")

# 3) download-finished box — same construction, non-modal for the shot
orig_exec = QMessageBox.exec


def instant(self):
    self.show()
    app.processEvents()
    self.grab().save(str(OUT / "3_done.png"))
    self.close()
    print("saved 3_done.png")
    return 0


QMessageBox.exec = instant
win._launch_update = lambda path: None
win._on_update_dl_done(Path("C:/Downloads/CZ-UPSCALER-Setup-1.1.0.exe"))
QMessageBox.exec = orig_exec

print("preview dir:", OUT)
