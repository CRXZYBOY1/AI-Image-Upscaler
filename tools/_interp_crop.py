"""Crop one word region and zoom 6x for pixel-level comparison."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["QT_QPA_PLATFORM"] = "windows:fontengine=freetype"

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication, QLabel, QVBoxLayout, QWidget

from app.ui.theme import load_app_fonts

app = QApplication(sys.argv)
fam = load_app_fonts()
tag = os.environ["TAG"]
pref = {"full": QFont.PreferFullHinting, "vert": QFont.PreferVerticalHinting,
        "no": QFont.PreferNoHinting}[os.environ.get("PREF", "full")]

w = QWidget()
w.setStyleSheet("background:#141A17;")
lay = QVBoxLayout(w)
lay.setContentsMargins(14, 10, 14, 10)
lay.setSpacing(9)
f = QFont(fam, 9)
f.setHintingPreference(pref)
app.setFont(f)
for text, size, weight in [
    ("ยอยากการ AI · ขนาดงานพิมพ์ 13px w600", 13, 600),
    ("ลากไฟล์มาวางจากที่นี่ PNG, JPG, TIFF 12px w600", 12, 600),
]:
    lbl = QLabel(text)
    lbl.setStyleSheet(f"color:#F6F7F6; font-size:{size}px; font-weight:{weight}; background:transparent;")
    lay.addWidget(lbl)
w.resize(760, 120)
app.processEvents()
pm = w.grab()
# crop the 13px row's Thai part (approx) and the 12px row
crop1 = pm.copy(130, 8, 220, 26).scaled(220*6, 26*6, Qt.IgnoreAspectRatio, Qt.FastTransformation)
crop1.save(os.path.join("tools", f"_px13_{tag}.png"))
crop2 = pm.copy(14, 40, 220, 26).scaled(220*6, 26*6, Qt.IgnoreAspectRatio, Qt.FastTransformation)
crop2.save(os.path.join("tools", f"_px12_{tag}.png"))
print("saved", tag)
