"""Phase 2: QT_SCALE_FACTOR set BEFORE QApplication (like real main.py)."""
import os, sys, tempfile
os.environ["APPDATA"] = os.environ["CZ_TEST_APPDATA"]
os.environ["QT_SCALE_FACTOR"] = "1.25"
os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import app.core.hardware as hardware
class _Fake:
    cuda_available=False; gpus=[]; total_ram_mb=32000; free_ram_mb=12000
    free_disk_mb=200000; torch_device="cpu"
hardware.detect = lambda: _Fake()
import app.core.state as state_module
state_module.detect = hardware.detect
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFont
from app.ui.theme import load_app_fonts
from app.ui.main_window import MainWindow
app = QApplication(sys.argv)
fam = load_app_fonts()
f = QFont(fam, 9); f.setHintingPreference(QFont.PreferVerticalHinting)
app.setFont(f)
win = MainWindow()
win.resize(1600, 900); win.show(); app.processEvents()
pm = win.grab()
print("rendered", pm.width(), "x", pm.height())
assert (pm.width(), pm.height()) == (2000, 1125), "scale factor not applied"
pm.save(os.path.join("tools", "_shot_rendscale125.png"))
win.close()
print("PASS: 1600x900 logical -> 2000x1125 physical at render_scale 125%")
