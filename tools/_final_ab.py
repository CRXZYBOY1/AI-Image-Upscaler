"""Final sharpness A/B: 6 rendering configs, 12px row at 6x."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["QT_QPA_PLATFORM"] = os.environ.get("PLAT", "windows")

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication, QLabel, QVBoxLayout, QWidget

from app.ui.theme import load_app_fonts

app = QApplication(sys.argv)
fam = load_app_fonts()
tag = os.environ["TAG"]
PREFS = {"vert": QFont.PreferVerticalHinting, "no": QFont.PreferNoHinting}
pref = PREFS[os.environ.get("PREF", "vert")]
strat = os.environ.get("STRAT", "")

w = QWidget()
w.setStyleSheet("background:#141A17;")
lay = QVBoxLayout(w)
lay.setContentsMargins(14, 10, 14, 10)
lay.setSpacing(9)
f = QFont(fam, 9)
f.setHintingPreference(pref)
if strat == "int":
    f.setStyleStrategy(QFont.ForceIntegerMetrics | QFont.PreferAntialias)
app.setFont(f)
lbl = QLabel("ลากไฟล์มาวางจากที่นี่ PNG, JPG ทั้งหมดการประมวลผล")
lbl.setStyleSheet("color:#F6F7F6; font-size:12px; font-weight:600; background:transparent;")
lay.addWidget(lbl)
lbl2 = QLabel("ขนาดงานพิมพ์ ความลึกสี AI")
lbl2.setStyleSheet("color:#F6F7F6; font-size:13px; font-weight:600; background:transparent;")
lay.addWidget(lbl2)
w.resize(700, 110)
app.processEvents()
pm = w.grab()
for i, lb in enumerate((lbl, lbl2)):
    g = lb.geometry()
    crop = pm.copy(g.adjusted(-2, 2, 0, -2))
    crop = crop.scaled(crop.width()*6, crop.height()*6, Qt.IgnoreAspectRatio, Qt.FastTransformation)
    crop.save(os.path.join("tools", f"_f{i}_{tag}.png"))
print("saved", tag)
