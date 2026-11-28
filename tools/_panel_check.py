"""Right-panel control audit: drive every control the way a user would and
prove it actually changes the job (request fields, output pixels, or state) —
no dead knobs. Run: .venv/Scripts/python.exe tools/_panel_check.py"""
from __future__ import annotations

import os
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["APPDATA"] = tempfile.mkdtemp(prefix="cz_panel_")

from PySide6.QtWidgets import QApplication

from app.core import i18n

i18n.set_language("th")
app = QApplication.instance() or QApplication([])

RESULTS: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = ""):
    RESULTS.append((name, ok, detail))
    print(("PASS" if ok else "FAIL"), name, ("— " + detail if detail else ""))


win = None
try:
    from app.ui.main_window import MainWindow

    win = MainWindow()
except Exception as e:
    print("FATAL: MainWindow failed to start:", e)
    raise SystemExit(1)

win.state.settings.auto_save_result = False  # silent checks: no saved files, no Explorer windows

from app.ai_engine.engine import Mode

app.processEvents()

# --- tiny structured test image (gradient + block + noise so each pass has work)
rng = np.random.default_rng(7)
src = np.zeros((48, 64, 3), np.uint8)
src[..., 0] = np.linspace(30, 220, 64, dtype=np.uint8)[None, :]
src[16:32, 24:40] = (200, 40, 40)
src = np.clip(src.astype(int) + rng.integers(0, 12, src.shape), 0, 255).astype(np.uint8)
win.state.doc.original = src
win.state.doc.path = "panel_test.png"
win.state.doc.name = "panel_test.png"
win._suggest_preset()
app.processEvents()

SPAN = "4xnomosuni-span"


def run_job(timeout=180):
    req_snap = None
    win.start_upscale()
    app.processEvents()
    req_snap = win.worker.request
    t0 = time.time()
    while win.worker.isRunning() or win.state.busy:
        app.processEvents()
        time.sleep(0.02)
        if time.time() - t0 > timeout:
            raise RuntimeError("job timeout")
    app.processEvents()
    return req_snap, win.state.doc.result, win.state.doc.stats


def diff(a, b) -> int:
    if a is None or b is None or a.shape != b.shape:
        return 999
    return int(np.abs(a.astype(int) - b.astype(int)).max())


# 1 ▸ work mode combo
win.work_combo.setCurrentIndex(win.work_combo.findData("sticker"))
app.processEvents()
check(
    "โหมดงาน: สติ๊กเกอร์",
    win._active_mode is Mode.TEXT_LOGO
    and win.text_toggle.isChecked()
    and win.export_color.currentText() == "CMYK"
    and win.export_format.currentText() == "pdf",
    f"mode={win._active_mode}, text={win.text_toggle.isChecked()}, "
    f"color={win.export_color.currentText()}, fmt={win.export_format.currentText()}",
)

# 2 ▸ model override dropdown
win.model_override.setCurrentIndex(win.model_override.findData(SPAN))
req, out, stats = run_job()
check("โมเดล AI (เลือกเอง): ใช้โมเดลที่เลือกจริง", stats.model_used == SPAN, f"used={stats.model_used}")
span_out = out.copy()

# 3 ▸ use-AI toggle OFF -> plain resize, back ON -> AI again
win.ai_toggle.switch.setChecked(False)
req, out, stats = run_job()
ai_off_used = stats.model_used
ai_off_out = out.copy()
win.ai_toggle.switch.setChecked(True)
req, out, stats = run_job()
check(
    "ใช้โมเดล AI: ปิด=ไม่ใช้AI เปิด=กลับมาใช้",
    (
        ("none" in ai_off_used.lower() or "lanczos" in ai_off_used.lower() or "resize" in ai_off_used.lower())
        and stats.model_used == SPAN
        and diff(ai_off_out, span_out) > 0
    ),
    f"off_used={ai_off_used}, on_used={stats.model_used}, pixel_diff={diff(ai_off_out, span_out)}",
)

# 4 ▸ scale segmented: 2x
win.scale_seg.set_value("2")
req, out, stats = run_job()
check(
    "ขนาดทำกิจ 2x: ผลลัพธ์ 2 เท่าจริง",
    out.shape[0] == src.shape[0] * 2 and out.shape[1] == src.shape[1] * 2,
    f"out={out.shape[1]}x{out.shape[0]}",
)
win.scale_seg.set_value("auto")

# 5 ▸ save-mode toggle caps the factor (8x requested -> 3x max)
win.scale_seg.set_value("8")
win.save_toggle.switch.setChecked(True)
req, out, stats = run_job()
check(
    "บูสต์เร็วพิเศษ (โหมดประหยัดแรม): จำกัด 3x",
    out.shape[0] == src.shape[0] * 3 and out.shape[1] == src.shape[1] * 3,
    f"8x requested -> out={out.shape[1]}x{out.shape[0]}",
)
win.save_toggle.switch.setChecked(False)
win.scale_seg.set_value("auto")

# 6 ▸ sharpen slider changes pixels (drive the INNER slider like a real drag —
# the wrapper's setValue is a silent setter used by apply_preset)
win.sharpen_slider.slider.setValue(0)
_, out_s0, _ = run_job()
win.sharpen_slider.slider.setValue(100)
_, out_s1, _ = run_job()
check(
    "ความคมชัด: 0% vs 100% ต่างกันจริง",
    diff(out_s0, out_s1) > 0 and win.state.settings.sharpen == 1.0,
    f"pixel_diff={diff(out_s0, out_s1)}, settings={win.state.settings.sharpen}",
)
win.sharpen_slider.slider.setValue(40)

# 7 ▸ noise segmented
win.noise_seg.set_value("none")
_, out_n0, _ = run_job()
win.noise_seg.set_value("max")
_, out_n1, _ = run_job()
check(
    "จุดรบกวน (Noise): ไม่ vs สูง ต่างกันจริง",
    diff(out_n0, out_n1) > 0,
    f"pixel_diff={diff(out_n0, out_n1)}",
)
win.noise_seg.set_value("light")

# 8 ▸ text protection flag rides the request
win.text_toggle.setChecked(False)
_, out, _ = run_job()
tp_off = win.worker.request.text_protection
win.text_toggle.setChecked(True)
_, out, _ = run_job()
check(
    "ปกป้องข้อความ: ธงเข้างานจริง",
    tp_off is False and win.worker.request.text_protection is True,
    f"off={tp_off}, on={win.worker.request.text_protection}",
)

# 9 ▸ tile size segmented
win.tile_seg.set_value("128")
_, out, _ = run_job()
ts_128 = win.worker.request.tile_size
win.tile_seg.set_value("auto")
_, out, _ = run_job()
check(
    "ขนาด Tile: 128 และ อัตโนมัติ",
    ts_128 == 128 and win.worker.request.tile_size in (0, None, 256, 512),
    f"128->{ts_128}, auto->{win.worker.request.tile_size}",
)

# 10 ▸ TTA segmented
win.tta_seg.set_value("2")
_, out, _ = run_job()
check("TTA = 2: ธงเข้างาน + รันผ่าน", win.worker.request.tta == 2, f"tta={win.worker.request.tta}")
win.tta_seg.set_value("0")

# 11 ▸ engine combo
win.engine_combo.setCurrentIndex(win.engine_combo.findData("cpu"))
app.processEvents()
dev_ok = win.state.settings.device == "cpu"
win.engine_combo.setCurrentIndex(win.engine_combo.findData("auto"))
app.processEvents()
check("AI Engine: cpu ถูกจำ, auto คืนค่า", dev_ok and win.state.settings.device == "auto")

# 12 ▸ print target fields (cm + DPI) drive the auto target
win.w_spin.setValue(3.0)  # height follows the source aspect (48/64 -> 2.25 cm)
win.dpi_combo.setCurrentIndex(win.dpi_combo.findData(150))
app.processEvents()
mirrored = abs(win.print_w.value() - 3.0) < 0.01
linked = abs(win.h_spin.value() - 2.25) < 0.15  # aspect link keeps the frame honest
_, out, _ = run_job()  # scale=auto -> target from cm fields: 3cm@150dpi=177px
check(
    "เป้าหมายพิมพ์ (กว้าง/สูง/DPI): คำนวณพิกเซลจริง + ส่งต่อหน้าพิมพ์",
    170 <= out.shape[1] <= 185 and mirrored and linked,
    f"3cm@150dpi -> out_w={out.shape[1]} (expect ~177), mirror_w={win.print_w.value()}, linked_h={win.h_spin.value()}",
)
win.w_spin.setValue(1.0)
win.h_spin.setValue(1.0)
win.dpi_combo.setCurrentIndex(win.dpi_combo.findData(300))

# 13 ▸ keep-alpha toggle -> result gains an alpha channel
win.alpha_toggle.switch.setChecked(True)
_, out, _ = run_job()
check("คงพื้นหลังโปร่งใส: ผลลัพธ์มีช่องอัลฟา", out.ndim == 3 and out.shape[2] == 4, f"channels={out.shape[2]}")
win.alpha_toggle.switch.setChecked(False)

# 14 ▸ compare toggle -> auto split view after job (off = no auto-switch;
# an existing split view from a previous job legitimately stays as-is)
win.compare_toggle.switch.setChecked(False)
win.split_btn.setChecked(False)
_, out, _ = run_job()
stays_off = not win.split_btn.isChecked()
win.compare_toggle.switch.setChecked(True)
_, out, _ = run_job()
auto_on = win.split_btn.isChecked()
win.compare_toggle.switch.setChecked(False)
check(
    "เปรียบเทียบก่อน-หลัง: ปิด=ไม่สลับเอง, เปิด=สลับ split ให้",
    stays_off and auto_on,
    f"off->{stays_off}, on->{auto_on}",
)

# 15 ▸ advanced disclosure
win.advanced_toggle.setChecked(True)
shown = not win.advanced_panel.isHidden()
win.advanced_toggle.setChecked(False)
check("ปุ่มปรับแต่งขั้นสูง: กดแล้วแผงกาง/พับ", shown and win.advanced_panel.isHidden())

# 16 ▸ face toggle (silent: never triggers the 188 MB download in this audit)
win._face_toggle_silent = True
win.face_toggle.switch.setChecked(True)
req, out, stats = run_job()
fp = win.worker.request.face_protection
win.face_toggle.switch.setChecked(False)
check("ปกป้องใบหน้า: ธงเข้างาน + รันผ่าน", fp is True and out is not None, f"flag={fp}, used={stats.model_used}")

# ---------------------------------------------------------------- summary
print("\n" + "=" * 60)
fails = [r for r in RESULTS if not r[1]]
print(f"TOTAL {len(RESULTS)}  PASS {len(RESULTS) - len(fails)}  FAIL {len(fails)}")
for name, _, detail in fails:
    print("  FAIL:", name, "—", detail)
win.close()
raise SystemExit(1 if fails else 0)
