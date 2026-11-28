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
labels = []
for text, size, weight in [
    ("ยอยากการ AI · ขนาดงานพิมพ์", 13, 600),
    ("ลากไฟล์มาวางจากที่นี่ PNG, JPG", 12, 600),
]:
    lbl = QLabel(text)
    lbl.setStyleSheet(f"color:#F6F7F6; font-size:{size}px; font-weight:{weight}; background:transparent;")
    lay.addWidget(lbl)
    labels.append(lbl)
w.resize(700, 120)
app.processEvents()
pm = w.grab()
for i, lbl in enumerate(labels):
    g = lbl.geometry()
    crop = pm.copy(g.adjusted(-2, 2, 0, -2))
    crop = crop.scaled(crop.width()*6, crop.height()*6, Qt.IgnoreAspectRatio, Qt.FastTransformation)
    crop.save(os.path.join("tools", f"_z{i}_{tag}.png"))
print("saved", tag)
