"""Render identical text with different hinting strategies; save 3x zooms."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "windows")

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QPainter
from PySide6.QtWidgets import QApplication, QLabel, QVBoxLayout, QWidget

from app.ui.theme import load_app_fonts

app = QApplication(sys.argv)
fam = load_app_fonts()
print("family:", fam)

SAMPLES = [
    ("ยอยากการ AI · ขนาดงานพิมพ์ 13px w600", 13, 600),
    ("ลากไฟล์มาวางจากที่นี่ PNG, JPG, TIFF 12px w600", 12, 600),
    ("การบีบอัด ความลึกสี โปรไฟล์สี 15px w800", 15, 800),
    ("เรียงข่ามา ตั้งค่าการประมวลผล 11px w600", 11, 600),
    ("เริ่มยามาทำงาน 900 กำหนดเอง 13px w900", 13, 900),
]

for name, strat in (
    ("full", QFont.PreferFullHinting),
    ("vert", QFont.PreferVerticalHinting),
    ("no",   QFont.PreferNoHinting),
):
    w = QWidget()
    w.setStyleSheet("background:#141A17;")
    lay = QVBoxLayout(w)
    lay.setContentsMargins(14, 10, 14, 10)
    lay.setSpacing(9)
    f = QFont(fam, 9)
    f.setHintingPreference(strat)
    app.setFont(f)
    for text, size, weight in SAMPLES:
        lbl = QLabel(text)
        lbl.setStyleSheet(f"color:#F6F7F6; font-size:{size}px; font-weight:{weight}; background:transparent;")
        lbl.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        lay.addWidget(lbl)
    w.resize(760, 220)
    pm = w.grab()
    zoom = pm.scaled(pm.width()*3, pm.height()*3, Qt.IgnoreAspectRatio, Qt.FastTransformation)
    out = os.path.join("tools", f"_hint_{name}.png")
    zoom.save(out)
    print("saved", out)
