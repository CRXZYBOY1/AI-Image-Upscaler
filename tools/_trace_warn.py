import os, sys, traceback
os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import app.core.hardware as hardware
class _Fake:
    cuda_available=False; gpus=[]; total_ram_mb=32000; free_ram_mb=12000
    free_disk_mb=200000; torch_device="cpu"
hardware.detect = lambda: _Fake()
import app.core.state as state_module
state_module.detect = hardware.detect

from PySide6.QtCore import qInstallMessageHandler

def handler(mode, ctx, msg):
    if "already has a parent" in msg:
        print(">>> CAUGHT:", msg)
        traceback.print_stack()
    else:
        print("[qt]", msg)

qInstallMessageHandler(handler)

from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFont
from app.ui.theme import load_app_fonts
from app.ui.main_window import MainWindow

app = QApplication(sys.argv)
fam = load_app_fonts()
f = QFont(fam, 9); f.setHintingPreference(QFont.PreferFullHinting)
app.setFont(f)
win = MainWindow()
win.show()
app.processEvents()
win.close()
