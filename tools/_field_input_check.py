"""End-to-end typing check on the REAL platform plugin (a small window opens
for a couple of seconds): click the size fields the way a user does and type.

Run: .venv/Scripts/python.exe tools/_field_input_check.py
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

os.environ["APPDATA"] = tempfile.mkdtemp(prefix="cz_live_")  # throwaway settings

from PySide6.QtCore import Qt, QPoint
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from app.core import i18n

i18n.set_language("th")
app = QApplication.instance() or QApplication([])

from app.ui.main_window import MainWindow

win = MainWindow()
win.state.settings.auto_save_result = False
win.resize(1100, 680)
win.show()
app.processEvents()
QTest.qWait(300)

img = np.full((60, 120, 3), 120, np.uint8)
img[..., 0] = np.linspace(20, 230, 120, dtype=np.uint8)[None, :]
win.state.doc.original = img
win.state.doc.path = "t.png"
win.state.doc.name = "t.png"
win._suggest_preset()
app.processEvents()

FAILS = []


def check(name, got, want):
    ok = got == want
    if not ok:
        FAILS.append(name)
    print(("  PASS " if ok else "  FAIL ") + f"{name:<46} got={got!r} want={want!r}")


def click_and_type(f, text, where=0.5):
    le = f.lineEdit()
    r = le.rect()
    QTest.mouseClick(le, Qt.LeftButton, Qt.NoModifier, QPoint(int(r.width() * where), r.height() // 2))
    app.processEvents()
    QTest.keyClicks(le, text)  # the line edit has focus: this is what the OS does
    app.processEvents()
    QTest.keyClick(le, Qt.Key_Return)
    app.processEvents()


print("== reported: type into the size field ==")
click_and_type(win.w_spin, "30")
check("click + type 30 in กว้าง", win.w_spin.value(), 30.0)
check("  -> ความสูง linked", win.h_spin.value(), 15.0)
check("  -> print target cm", win.print_w.value(), 30.0)

print("\n== again, straight after (the case that used to stick) ==")
click_and_type(win.w_spin, "150")
check("click + type 150 again", win.w_spin.value(), 150.0)

print("\n== clicking straight onto a digit ==")
for where in (0.1, 0.2, 0.4, 0.6, 0.9):
    click_and_type(win.w_spin, "20", where)
    check(f"click at {where:.0%} of field, type 20", win.w_spin.value(), 20.0)

print("\n== height field ==")
click_and_type(win.h_spin, "8")
check("click + type 8 in สูง", win.h_spin.value(), 8.0)

print("\n== other numeric fields ==")
for f, name, text, want in (
    (win.print_w, "print width", "60", 60.0),
    (win.print_h, "print height", "45", 45.0),
    (win.print_bleed, "print bleed mm", "5", 5),
    (win.print_margin, "print safe margin mm", "12", 12),
    (win.set_tile, "settings tile", "512", 512),
    (win.set_overlap, "settings overlap", "64", 64),
    (win.set_threads, "settings threads", "8", 8),
):
    click_and_type(f, text)
    check(name, f.value(), want)

print("\n== decimals and the minimum ==")
click_and_type(win.w_spin, "2.5")
check("type 2.5", win.w_spin.value(), 2.5)
click_and_type(win.w_spin, "0.5")
check("type 0.5 (field minimum)", win.w_spin.value(), 0.5)

win.close()
print("\n" + "=" * 60)
print(f"TOTAL {len(FAILS)} FAIL" if FAILS else "ALL PASS")
for n in FAILS:
    print("  FAIL:", n)
raise SystemExit(1 if FAILS else 0)
