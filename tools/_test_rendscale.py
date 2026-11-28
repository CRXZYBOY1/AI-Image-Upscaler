"""Verify render_scale: settings UI row + QT_SCALE_FACTOR rendering."""
import os, sys, tempfile
os.environ["APPDATA"] = tempfile.mkdtemp(prefix="cz_test_")
os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app.core.hardware as hardware
class _Fake:
    cuda_available=False; gpus=[]; total_ram_mb=32000; free_ram_mb=12000
    free_disk_mb=200000; torch_device="cpu"
hardware.detect = lambda: _Fake()
import app.core.state as state_module
state_module.detect = hardware.detect

# --- 1. default: no QT_SCALE_FACTOR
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
win.show_page("settings"); app.processEvents()

# settings row exists with right values
rs = win.set_renderscale
vals = [rs.itemData(i) for i in range(rs.count())]
assert vals == [1.0, 1.1, 1.25], vals
assert float(rs.currentData()) == 1.0
# hint translated (th default)
from app.core.i18n import t
assert "เรนเดอร์" in win.set_rendscale_hint.text()
print("PASS 1: settings UI row + default 100%")

# change to 1.25 and save -> toast + persisted
rs.setCurrentIndex(2)
win.save_settings()
from app.core.settings import Settings
s = Settings.load()
assert s.render_scale == 1.25, s.render_scale
print("PASS 2: save persisted render_scale=1.25")
win.close()

# --- 2. restart sim: QT_SCALE_FACTOR=1.25 (as main.py would set)
os.environ["QT_SCALE_FACTOR"] = "1.25"
win2 = MainWindow()
win2.resize(1600, 900); win2.show(); app.processEvents()
pm = win2.grab()
print("PASS 3: render_scale=1.25 renders,", pm.width(), "x", pm.height(),
      "(1600x900 logical * 1.25 =", int(1600*1.25), "px physical)")
assert pm.width() == 2000 and pm.height() == 1125
pm.save(os.path.join("tools", "_shot_rendscale125.png"))
win2.close()
print("ALL OK")
