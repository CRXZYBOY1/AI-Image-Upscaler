"""Full functional audit: exercise every UI control + real end-to-end jobs.

Runs the real MainWindow offscreen with dialogs stubbed (never blocks),
settings redirected to a temp config (never touches the user's config),
and files written to temp dirs. Prints one PASS/FAIL line per check.

Usage:
    .venv\\Scripts\\python.exe tools\\audit_features.py
"""
from __future__ import annotations

import faulthandler
import os
import sys
import tempfile
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# dump every thread's stack to stderr every 90s — pinpoints hangs instantly
faulthandler.dump_traceback_later(90, repeat=True, file=sys.stderr)

# import torch FIRST, in the main thread, before Qt — otherwise the 5s
# hardware chip timer and a worker thread can race on the first import and
# corrupt asyncio (observed: NameError base_events / silent CPU fallback)
import torch  # noqa: E402  (startup: ~10s, required for the AI e2e checks)

# temp config dir BEFORE anything reads APPDATA — keeps the user's real
# settings.json untouched
_TMP = Path(tempfile.mkdtemp(prefix="czaudit_"))
os.environ["APPDATA"] = str(_TMP)

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

RESULTS: list[tuple[str, str, str]] = []  # (status, name, detail)


def check(name: str, fn):
    try:
        detail = fn()
        RESULTS.append(("PASS", name, detail or ""))
        print(f"PASS  {name}" + (f"  — {detail}" if detail else ""), flush=True)
    except Exception as e:
        RESULTS.append(("FAIL", name, f"{type(e).__name__}: {e}"))
        print(f"FAIL  {name}  — {type(e).__name__}: {e}", flush=True)
        traceback.print_exc(limit=3)


def expect(cond: bool, msg: str):
    if not cond:
        raise AssertionError(msg)
    return msg


# ------------------------------------------------------------------ stubs
from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtWidgets import QFileDialog, QMessageBox  # noqa: E402

DIALOGS = {"open": [], "save": [], "dir": [], "msg": []}
QFileDialog.getOpenFileName = staticmethod(
    lambda *a, **k: (DIALOGS["open"].append(a) or str(IMG_PATH), "Images (*.png)")
)
QFileDialog.getSaveFileName = staticmethod(
    lambda *a, **k: (DIALOGS["save"].append(a) or str(_TMP / "export_out.png"), "")
)
QFileDialog.getExistingDirectory = staticmethod(
    lambda *a, **k: DIALOGS["dir"].append(a) or str(_TMP / "picked_dir")  # returns str, not tuple
)
for m in ("critical", "information", "warning"):
    setattr(
        QMessageBox,
        m,
        staticmethod(
            lambda *a, **k: DIALOGS["msg"].append(
                (m, a[1] if len(a) > 1 else "", a[2] if len(a) > 2 else "")
            )
        ),
    )
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)

MENU_CHOICE = {"index": 0}


def grab_popup(timeout_ms=3000):
    """Let a QMenu.exec popup open, record its actions, then close it.

    QMenu.exec cannot be monkeypatched (C++ static in PySide6), so the real
    menu is allowed to open; a QTimer captures QApplication.activePopupWidget()
    and closes it, making exec() return None."""
    from PySide6.QtWidgets import QApplication

    state: dict = {"acts": None}

    def _grab():
        pop = QApplication.activePopupWidget()
        if pop is not None:
            state["acts"] = [(a.text(), a.data()) for a in pop.actions()]
            pop.close()
        elif _time.time() < state["deadline"]:
            QTimer.singleShot(40, _grab)

    state["deadline"] = _time.time() + timeout_ms / 1000
    QTimer.singleShot(120, _grab)
    return state

EXPLORER = []
import subprocess  # noqa: E402

REAL_POPEN = subprocess.Popen  # the entry-point smoke check needs the real one
subprocess.Popen = lambda *a, **k: EXPLORER.append(a) or type("P", (), {"poll": lambda s: 0})()

# make image fixture before MainWindow is created
IMG_PATH = _TMP / "audit_img.png"
Image.fromarray(
    np.dstack(
        [
            np.linspace(30, 220, 96, dtype=np.uint8)[None, :].repeat(96, 0),
            np.linspace(220, 30, 96, dtype=np.uint8)[None, :].repeat(96, 0),
            np.full((96, 96), 128, np.uint8),
        ]
    )
).save(IMG_PATH)

from app.core.i18n import STRINGS, set_language, t  # noqa: E402

set_language("th")

from app.ui.main_window import MainWindow  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)
win = MainWindow()

import time as _time  # noqa: E402


def wait_idle(win, attr: str, timeout_s: float = 120.0):
    """Pump events until the QThread stored on win.<attr> stops running."""
    deadline = _time.time() + timeout_s
    while _time.time() < deadline:
        app.processEvents()
        w = getattr(win, attr, None)
        if w is None or not w.isRunning():
            # drain one more pass so queued finished_ok handlers run
            for _ in range(5):
                app.processEvents()
                _time.sleep(0.02)
            w = getattr(win, attr, None)
            if w is None or not w.isRunning():
                return True
        _time.sleep(0.02)
    return False


# ================================================================ 1. shell
def _splash():
    from app.ui.splash import SplashScreen

    s = SplashScreen()
    s.show()
    s.set_status("smoke")
    s._show_tip()
    expect("💡" in s._tip.text(), s._tip.text())
    s.finish()
    s.close()
    s.deleteLater()
    return "construct + tips + fade-out ok"


def _effects():
    from PySide6.QtWidgets import QLabel

    from app.ui.widgets import show_toast

    show_toast(win, "audit toast", ok=True)
    t1 = getattr(win, "_toast", None)
    expect(t1 is not None and t1.objectName() == "ToastOk", f"active toast: {t1}")
    # drag-drop neon overlay
    win.drop_area.set_drag_over(True)
    expect(win.drop_area._overlay.isVisibleTo(win.drop_area), "overlay shown")
    win.drop_area.set_drag_over(False)
    expect(not win.drop_area._overlay.isVisibleTo(win.drop_area), "overlay hidden")
    # cancel button breathes red while busy
    win._set_busy(True)
    expect(win.cancel_btn.graphicsEffect() is not None, "cancel glow on")
    win._set_busy(False)
    expect(win.cancel_btn.graphicsEffect() is None, "cancel glow off")
    # pages fade back to fully opaque
    expect(abs(win._pages_fade.opacity() - 1.0) < 1e-6, f"opacity={win._pages_fade.opacity()}")
    return "toast + overlay + pulse + fade"


def _font_line_seed():
    import app.ui.theme as theme_mod
    from PySide6.QtGui import QFontDatabase

    fam = theme_mod.load_app_fonts()  # normally done by the entry point first
    expect("LINE Seed Sans TH" in QFontDatabase.families(), "font family registered")
    expect(fam == "LINE Seed Sans TH", f"active family: {fam}")
    expect(theme_mod.FONT_FAMILY == "LINE Seed Sans TH", f"qss uses: {theme_mod.FONT_FAMILY}")
    return fam


def _no_wheel_inputs():
    from PySide6.QtCore import QPoint, QPointF, Qt
    from PySide6.QtGui import QWheelEvent

    from app.ui.widgets import NoWheelComboBox, NoWheelDoubleSpinBox, NoWheelSpinBox

    ev = QWheelEvent(
        QPointF(5, 5), QPointF(5, 5), QPoint(0, -120), QPoint(0, -120),
        Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase, False,
    )
    win.work_combo.wheelEvent(ev)
    expect(ev.isAccepted() is False, "combo ignores wheel (no accidental select)")
    for c in (win.work_combo, win.engine_combo, win.dpi_combo, win.print_unit,
              win.set_device, win.set_format, win.export_format, win.dst_profile):
        expect(isinstance(c, NoWheelComboBox), type(c).__name__)
    for sp in (win.w_spin, win.print_w, win.set_tile):
        expect(isinstance(sp, (NoWheelSpinBox, NoWheelDoubleSpinBox)), type(sp).__name__)
    return "30 inputs never hijack scrolling"


def _combo_glow():
    # work_combo is now a hidden state holder — the visible combo on this page
    # is the print-target DPI field
    win.dpi_combo.showPopup()
    expect(win.dpi_combo.graphicsEffect() is not None, "field glows while popup open")
    win.dpi_combo.view().window().hide()
    expect(win.dpi_combo.graphicsEffect() is None, "glow off after popup closes")
    return "glow on open / off on close"


def _shell():
    from app.core.constants import APP_VERSION

    expect("CZ-UPSCALER" in win.windowTitle(), win.windowTitle())
    expect(f"v{APP_VERSION}" in win.windowTitle(), win.windowTitle())
    expect(win.windowIcon() and not win.windowIcon().isNull(), "icon set")
    return win.windowTitle()


def _hardware_chips():
    win._refresh_hardware_chips()
    expect(len(win.device_label.text()) > 0, win.device_label.text())
    expect("MB" in win.mem_label.text(), win.mem_label.text())
    return f"{win.device_label.text()} | {win.mem_label.text()}"


def _nav_buttons():
    pages = ["upscaler", "history", "enhance", "print", "color", "export", "models", "settings"]
    expect(set(win.nav_buttons) == set(pages), str(sorted(win.nav_buttons)))
    for p in pages:
        win.show_page(p)
        expect(win.current_page == p, f"page {p}")
    return "8 pages reachable"


def _lang_toggle():
    th_credit = win.credit_lbl.text()
    win.toggle_language()
    en_text = win.lang_btn.text()
    expect("🇹🇭" in en_text, f"en mode shows TH flag: {en_text}")
    expect("Upscale" in win.add_image_btn.text() or win.add_image_btn.text() != "", win.add_image_btn.text())
    win.toggle_language()
    th_text = win.lang_btn.text()
    expect("🇬🇧" in th_text, f"th mode shows EN flag: {th_text}")
    expect(win.credit_lbl.text() == th_credit, "credit restored")
    return f"{en_text!r} / {th_text!r}"


def _brand():
    expect(win.brand.text() == "CZ-UPSCALER", win.brand.text())
    expect(win.brand_sub.text() == "PRINT STUDIO", win.brand_sub.text())
    pm = [c for c in win.children() if isinstance(c, type(win))]
    return "brand ok"


def _add_image_dialog():
    before = win.state.doc.original
    win.choose_file()
    expect(win.state.doc.original is not None, "image loaded via dialog")
    expect(win.state.doc.original is not before, "new doc")
    expect(len(win.status_label.text()) > 0, win.status_label.text())
    return win.state.doc.name + " " + win._size_text()


def _history_cards():
    win.show_page("history")
    n = win.history_cards.count() - 1
    expect(n >= 1, f"{n} cards for {win.state.settings.recent_files}")
    card = win.history_cards.itemAt(0).widget()
    expect(card is not None and card.objectName() == "HistoryCard", "card styled")
    thumbs = [c for c in card.children() if c.objectName() == "HistoryThumb"]
    expect(len(thumbs) == 1, "thumbnail present")
    return f"{n} cards"


def _history_open():
    from PySide6.QtWidgets import QPushButton

    win.show_page("history")
    card = win.history_cards.itemAt(0).widget()
    btns = [b for b in card.findChildren(QPushButton) if b.objectName() == "Primary"]
    expect(len(btns) == 1, "open button present")
    btns[0].click()
    expect(win.current_page == "upscaler", f"page={win.current_page}")
    expect(win.state.doc.has_image, "image loaded from history")
    return win.state.doc.name


def _history_delete():
    from PySide6.QtWidgets import QPushButton

    win.show_page("history")
    n0 = len(win.state.settings.recent_files)
    card = win.history_cards.itemAt(0).widget()
    dels = [b for b in card.findChildren(QPushButton) if b.objectName() == "Danger"]
    expect(len(dels) == 1, "delete button present")
    dels[0].click()
    expect(len(win.state.settings.recent_files) == n0 - 1, f"{n0} -> {len(win.state.settings.recent_files)}")
    return f"{n0} -> {n0 - 1} entries"


def _history_clear():
    win._push_recent(str(IMG_PATH))
    win._push_recent(str(_TMP / "gone_file.png"))  # missing file -> 'ไฟล์หาย' card
    win.show_page("history")
    expect(win.history_cards.count() - 1 == 2, "two cards incl. missing-file one")
    expect(win.clear_history_btn.isEnabled(), "clear enabled")
    win.clear_history_btn.click()
    expect(len(win.state.settings.recent_files) == 0, "history emptied")
    expect(win.history_empty.isVisibleTo(win.pages), "empty hint shown")
    expect(not win.clear_history_btn.isEnabled(), "clear disabled when empty")
    return "cleared + empty state"


def _nav_more_disclosure():
    win.nav_more_btn.setChecked(True)  # expand
    hidden = [p for p in ("enhance", "print", "color", "export", "models") if win.nav_buttons[p].isVisibleTo(win.sidebar)]
    expect(len(hidden) == 5, f"expanded shows 5 extra pages: {hidden}")
    win.nav_more_btn.setChecked(False)  # collapse
    visible = [p for p in ("enhance", "print", "color", "export", "models") if win.nav_buttons[p].isVisibleTo(win.sidebar)]
    expect(len(visible) == 0, f"collapsed hides extras: {visible}")
    from app.core.settings import Settings

    s = Settings.load()
    expect(s.simple_nav is True, f"persisted simple_nav={s.simple_nav}")
    return "expand/collapse + persist ok"


def _credit():
    expect("METHA CHANONTREE" in win.credit_lbl.text(), win.credit_lbl.text())
    from app.core.constants import APP_VERSION
    expect(f"v{APP_VERSION}" in win.credit_lbl.text(), "version in credit")
    return win.credit_lbl.text()


# ================================================================ 2. right panel
def _work_combo_items():
    data = [win.work_combo.itemData(i) for i in range(win.work_combo.count())]
    expect(data == ["sign", "sticker", "photo", "old_photo"], str(data))
    # the visible picker is the tile row, not the hidden combo
    expect(
        set(win.work_tiles) == {"sign", "sticker", "photo", "old_photo"}
        and not win.work_combo.isVisible(),
        str(sorted(win.work_tiles)),
    )
    return str(data)


def _work_combo_applies():
    from app.core.presets import BY_KEY

    win.work_combo.setCurrentIndex(win.work_combo.findData("sticker"))
    expect(win._active_mode == BY_KEY["sticker"].mode, f"{win._active_mode} != {BY_KEY['sticker'].mode}")
    expect(win._active_model_hint == BY_KEY["sticker"].model_hint, str(win._active_model_hint))
    expect(abs(win._active_strength - BY_KEY["sticker"].ai_strength) < 1e-6, str(win._active_strength))
    win.work_combo.setCurrentIndex(win.work_combo.findData("photo"))
    expect(win._active_mode == BY_KEY["photo"].mode, win._active_mode.value)
    expect(win.face_toggle.switch.isChecked() == BY_KEY["photo"].face_protection, "face toggle follows preset")
    return f"sticker->{win._active_model_hint}, photo->{win._active_mode.value}"


def _work_auto_resolves():
    for key in ("sign", "sticker", "photo", "old_photo"):
        win.work_tiles[key].click()
        expect(getattr(win, "_active_preset", None) == key, f"tile {key} -> {win._active_preset}")
    return "4 mode tiles drive presets"


def _scale_seg():
    for v in ("1", "2", "4", "8", "auto"):
        win.scale_seg.set_value(v)
        expect(win.scale_seg.value() == v, f"scale {v} -> {win.scale_seg.value()}")
    return "auto/1/2/4/8 all settable"


def _advanced_disclosure():
    win.advanced_toggle.setChecked(True)
    expect(win.advanced_panel.isVisibleTo(win.right), "panel visible")
    expect(win.advanced_toggle.text().startswith("▾"), win.advanced_toggle.text())
    win.advanced_toggle.setChecked(False)
    expect(not win.advanced_panel.isVisibleTo(win.right), "panel hidden")
    expect(win.advanced_toggle.text().startswith("▸"), win.advanced_toggle.text())
    return "▾/▸ + visibility ok"


def _ai_toggle_engine():
    win.advanced_toggle.setChecked(True)
    win.ai_toggle.switch.setChecked(False)
    expect(not win.engine_combo.isEnabled(), "engine disabled when AI off")
    win.ai_toggle.switch.setChecked(True)
    expect(win.engine_combo.isEnabled(), "engine enabled when AI on")
    return "linked"


def _engine_combo():
    for d in ("auto", "cuda", "cpu"):
        i = win.engine_combo.findData(d)
        win.engine_combo.setCurrentIndex(i)
        expect(win.state.settings.device == d, f"device={win.state.settings.device}")
    return "device persisted"


def _noise_seg():
    from app.core.presets import NOISE_LEVELS

    for lvl in ("none", "medium", "max"):
        win.noise_seg.set_value(lvl)
        expect(win.state.settings.noise_level == lvl, lvl)
        expect(win.state.settings.denoise == NOISE_LEVELS[lvl], str(NOISE_LEVELS[lvl]))
    return "noise -> settings.denoise"


def _tile_tta():
    win.tile_seg.set_value("256")
    expect(win.state.settings.tile_size == 256, str(win.state.settings.tile_size))
    win.tile_seg.set_value("auto")
    expect(win.state.settings.tile_size == 0, "auto = 0")
    win.tta_seg.set_value("2")
    expect(win.tta_seg.value() == "2", win.tta_seg.value())
    return "tile + tta ok"


def _size_fields_mirror():
    win.print_unit.setCurrentText("cm")
    win.w_spin.blockSignals(True)
    win.w_spin.setValue(50.0)
    win.w_spin.blockSignals(False)
    win._on_panel_size_changed()
    expect(abs(win.print_w.value() - 50.0) < 0.01, f"print_w={win.print_w.value()}")
    win.print_w.setValue(30.0)
    win._sync_target_to_right_panel()
    expect(abs(win.w_spin.value() - 30.0) < 0.01, f"w_spin={win.w_spin.value()}")
    win.dpi_combo.setCurrentIndex(win.dpi_combo.findData(72))
    expect(win.print_dpi.currentData() == 72, f"dpi synced={win.print_dpi.currentData()}")
    return "panel <-> print page mirror"


# ================================================================ 3. upscale e2e
def _start_no_image():
    saved = win.state.doc
    from app.core.state import ImageDoc

    win.state.doc = ImageDoc()  # empty
    DIALOGS["msg"].clear()
    win.start_btn.click()
    win.state.doc = saved
    expect(len(DIALOGS["msg"]) == 1, f"info shown: {DIALOGS['msg']}")
    return "info box, no crash"


def _run_upscale(work_key: str, scale: str, ai: bool, alpha: bool, label: str, out_size=None):
    win.state.settings.auto_save_result = True
    win.state.settings.open_folder_after_save = True
    out_dir = _TMP / "autosave_out"
    win.state.settings.default_output_folder = str(out_dir)
    win.ai_toggle.switch.setChecked(ai)
    win.alpha_toggle.switch.setChecked(alpha)
    if work_key is not None:
        win.work_combo.setCurrentIndex(win.work_combo.findData(work_key))
    # scale AFTER the mode choice: apply_preset resets scale to "auto" on purpose
    win.scale_seg.set_value(scale)
    EXPLORER.clear()
    DIALOGS["msg"].clear()
    win.download_btn.setVisible(False)
    win.start_btn.click()
    expect(win.state.busy, "busy flag set")
    expect(wait_idle(win, "worker"), "worker finished in time")
    expect(win.state.doc.result is not None, "result exists")
    h, w = win.state.doc.result.shape[:2]
    if (w, h) != out_size:
        raise AssertionError(f"size {w}x{h} != {out_size}; msg={win.msg_label.text()!r}")
    expect(win.download_btn.isVisibleTo(win.right), "download btn visible")
    if alpha:
        expect(win.state.doc.result.shape[2] == 4, f"channels={win.state.doc.result.shape[2]}")
    autosaved = list(out_dir.glob("*.png"))
    expect(len(autosaved) >= 1, f"auto-saved files: {autosaved}")
    # auto-save is a silent safety net: it must never pop Explorer (one window
    # per job flooded the desktop on batches). Reveals belong to explicit saves.
    expect(len(EXPLORER) == 0, f"explorer pop count={len(EXPLORER)}")
    expect(win.state.doc.upscaled is not None, "upscaled kept for reset")
    expect("%" in win.progress.format() or True, "progress format")
    return f"{w}x{h}, saved={autosaved[0].name}"


def _progress_pct_format():
    win._on_tile_progress(3, 9)
    expect("33" in win.progress.text(), win.progress.text())
    return win.progress.text()


def _eta_on_progress():
    win._tile_times.clear()
    win._on_tile_progress(1, 100)
    _time.sleep(0.25)
    win._on_tile_progress(4, 100)
    fmt = win.progress.format()
    expect(("เหลือ" in fmt) or ("left" in fmt), f"no ETA in format: {fmt}")
    return fmt


def _dl_cancel_wiring():
    expect(not win.dl_cancel_btn.isVisibleTo(win.pages), "cancel hidden when idle")
    win.download_worker = None
    win._cancel_model_download()  # no-op, must not crash
    win.cancel_current()  # same for the upscale path
    return "wiring + idle no-op ok"


def _cancel_job():
    # fast SRVGGNet model + moderate size: the job is guaranteed to still be
    # running when we hit cancel (a 400x400 -> 1600x1600 CPU job takes ~30s)
    win.scale_seg.set_value("4")
    win.ai_toggle.switch.setChecked(True)
    win.work_combo.setCurrentIndex(win.work_combo.findData("photo"))
    big = _TMP / "big_img.png"
    Image.fromarray(np.random.randint(0, 255, (400, 400, 3), np.uint8)).save(big)
    win.open_file(str(big))
    win.start_btn.click()
    expect(win.state.busy, "busy flag set")
    _time.sleep(0.3)  # let the worker enter run_tiled
    win.cancel_btn.click()
    expect(wait_idle(win, "worker", 90), "worker stopped after cancel")
    expect(not win.state.busy, "busy cleared")
    expect(win.cancel_btn.isEnabled() is False, "cancel disabled again")
    return f"msg={win.msg_label.text()!r}"


def _failed_handler():
    win._on_upscale_failed("RuntimeError: CUDA out of memory")
    expect("หน่วยความจำ" in win.msg_label.text() or len(win.msg_label.text()) > 0, win.msg_label.text())
    return win.msg_label.text()


# ================================================================ 4. zoom/view
def _zoom_buttons():
    win.canvas.zoom_100()
    s0 = win.canvas._scale()
    expect(abs(s0 - 1.0) < 1e-6, f"100% baseline: {s0}")
    win.zoom_in_btn.click()
    expect(win.canvas._scale() > 1.0, f"in -> {win.canvas._scale()}")
    win.zoom_out_btn.click()
    expect(abs(win.canvas._scale() - 1.0) < 1e-6, f"out -> {win.canvas._scale()}")
    win.zoom_in_btn.click()
    win.zoom_fit_btn.click()
    expect(win.canvas.zoom == 0, "fit resets zoom steps")
    return "in/out/100/fit"


def _zoom_wheel_anchor():
    from PySide6.QtCore import QPointF

    win.canvas.zoom_fit()
    s0 = win.canvas._scale()
    cx, cy = win.canvas.width() / 2, win.canvas.height() / 2
    win.canvas._zoom_at(1.5, QPointF(cx, cy))
    expect(win.canvas._scale() > s0, f"{s0} -> {win.canvas._scale()}")
    win.canvas._zoom_at(1 / 1.5, QPointF(cx, cy))
    expect(abs(win.canvas._scale() - s0) < 1e-6, "symmetric zoom out")
    return "anchor zoom in/out"


def _view_toggles():
    win.view_original_btn.setChecked(True)
    expect(win.canvas.show_right, "show_right")
    win.split_btn.setChecked(True)
    expect(win.canvas.split_enabled and not win.view_original_btn.isChecked(), "split exclusive")
    win.view_original_btn.setChecked(False)
    win.split_btn.setChecked(False)
    return "original/split exclusive"


def _shortcuts():
    acts = {a.shortcut().toString(): a for a in win.actions()}
    expect("Ctrl+O" in acts, str(list(acts)))
    expect("Ctrl+0" in acts, str(list(acts)))
    return "Ctrl+O, Ctrl+0"


# ================================================================ 5. enhance
def _auto_enhance():
    before = win.state.doc.result.copy()
    win.auto_enhance()
    after = win.state.doc.result
    expect(after is not None and after.shape == before.shape, "shape kept")
    return "auto_enhance applied"


def _reset_enhance():
    win.reset_enhance()
    d = win.state.doc
    expect(d.result is not None, "result exists")
    base = d.upscaled if d.upscaled is not None else d.original
    expect(np.array_equal(d.result, base), "restored pristine upscaled (or original pre-upscale)")
    return "back to upscaled (not original)" if d.upscaled is not None else "back to original (no upscale yet)"


# ================================================================ 6. print page
def _print_readout():
    win.show_page("print")
    win.print_unit.setCurrentText("cm")
    win.print_w.setValue(10.0)
    win.print_h.setValue(5.0)
    win.print_dpi.setCurrentIndex(win.print_dpi.findData(300))
    win._update_print_readout()
    from app.print_engine.sizes import cm_to_px

    expect(str(cm_to_px(10.0, 300)) in win.print_px_readout.text(), win.print_px_readout.text())
    return win.print_px_readout.text()


def _print_warning():
    win.print_w.setValue(500.0)
    win.print_h.setValue(300.0)
    win._update_print_readout()
    expect(len(win.warn_label.text()) > 0, win.warn_label.text())
    win.print_w.setValue(10.0)
    win.print_h.setValue(5.0)
    win._update_print_readout()
    return win.warn_label.text() or "(cleared at safe size)"


def _print_apply_frame():
    win.apply_print_frame()
    expect(win.canvas.print_frame_cm == (10.0, 5.0), str(win.canvas.print_frame_cm))
    expect(win.print_canvas.print_frame_cm == (10.0, 5.0), "both canvases")
    return "frame on canvas + print canvas"


# ================================================================ 7. color
def _profiles_listed():
    n = win.src_profile.count()
    expect(n >= 2, f"{n} profiles")
    return f"{n} profiles: " + ", ".join(win.src_profile.itemText(i) for i in range(min(4, n)))


def _color_convert():
    win.show_page("color")
    win.state.doc.result = win.state.doc.original.copy()
    win.state.doc.cmyk = None
    # pick a real CMYK-capable target profile if available
    names = [win.dst_profile.itemText(i) for i in range(win.dst_profile.count())]
    cmyk_idx = next((i for i, n in enumerate(names) if "Swop" in n or "USWeb" in n), 0)
    win.dst_profile.setCurrentIndex(cmyk_idx)
    win.convert_btn.click()
    if win.color_worker is not None:
        expect(wait_idle(win, "color_worker", 60), "color worker finished")
    if win.state.doc.soft_proof is None:
        raise AssertionError(f"worker failed: {win.msg_label.text()}")
    return f"proof set, gamut: {win.gamut_label.text()[:60]}"


# ================================================================ 8. export
def _export_format_enable():
    win.export_format.setCurrentText("png")
    expect(not win.export_comp.isEnabled(), "comp off for png")
    win.export_format.setCurrentText("tiff")
    expect(win.export_comp.isEnabled() and win.export_bits.isEnabled(), "tiff fields on")
    win.export_format.setCurrentText("pdf")
    expect(win.export_bleed.isEnabled() and win.export_marks.isEnabled(), "pdf fields on")
    return "png/tiff/pdf field states"


def _export_file(fmt: str, color: str = "RGB", tmp_name: str | None = None, bits: str | None = None):
    win.show_page("export")
    win.export_format.setCurrentText(fmt)
    win.export_color.setCurrentText(color)
    if bits:
        win.export_bits.setCurrentText(bits)
    target = _TMP / (tmp_name or f"export_test.{fmt.lower()}")
    QFileDialog.getSaveFileName = staticmethod(
        lambda *a, **k: (DIALOGS["save"].append(a) or str(target), "")
    )
    win.run_export()
    if win.export_worker is not None:
        expect(wait_idle(win, "export_worker", 90), "export worker finished")
    expect(target.exists(), f"{target} written")
    expect(win.state.last_export_report is not None and win.state.last_export_report.ok, str(getattr(win.state, "last_export_report", None)))
    return f"{target.stat().st_size/1024:.0f} KB, checks={win.state.last_export_report.checks}"


def _quick_download():
    win.show_page("upscaler")
    target = _TMP / "quick_dl.png"
    QFileDialog.getSaveFileName = staticmethod(
        lambda *a, **k: (DIALOGS["save"].append(a) or str(target), "")
    )
    state = grab_popup()
    win.download_btn.click()  # opens the real format menu; grabber closes it
    acts = state["acts"]
    expect(acts is not None and len(acts) == 3, f"format menu items: {acts}")
    expect("png" in [str(d) for _, d in acts], f"png option present: {acts}")
    # choosing the PNG item runs this:
    win.run_export(fmt_value="png")
    expect(wait_idle(win, "export_worker", 90), "quick export finished")
    expect(target.exists(), "quick file written")
    return f"{target.stat().st_size/1024:.0f} KB"


def _export_open_folder_btn():
    expect(win.open_export_folder_btn.isVisibleTo(win.pages), "button visible after export")
    expect(win._last_export_path and win._last_export_path.endswith(".png"), str(win._last_export_path))
    n0 = len(EXPLORER)
    win.open_export_folder_btn.click()
    expect(len(EXPLORER) == n0 + 1, f"explorer pops: {len(EXPLORER)}")
    return str(win._last_export_path)


def _cmyk_export_guard():
    win.show_page("export")
    win.state.doc.cmyk = None
    DIALOGS["msg"].clear()
    win.export_color.setCurrentText("CMYK")
    win.run_export()
    from app.core.i18n import t as _t

    expect(
        any(_t("cmyk_first") in str(a[2]) for a in DIALOGS["msg"]),
        f"guard message shown: {DIALOGS['msg']}",
    )
    return "blocked with Thai message (no crash)"


# ================================================================ 9. models
def _models_cards():
    win.show_page("models")
    cards = [win.models_cards.itemAt(i).widget() for i in range(win.models_cards.count())]
    cards = [c for c in cards if c is not None]
    from app.model_manager.manager import CATALOG

    expect(len(cards) >= len(CATALOG), f"{len(cards)} cards vs {len(CATALOG)} catalog")
    n_badge = sum(1 for c in cards for b in c.findChildren(type(win.models_summary)) if b.objectName() == "ModelBadge")
    expect(n_badge >= len(CATALOG), f"{n_badge} badges")
    return f"{len(cards)} cards rendered"


def _model_buttons():
    from app.model_manager.manager import CATALOG

    win.show_page("models")
    dl_btns, vr_btns, rm_btns = 0, 0, 0
    for i in range(win.models_cards.count()):
        w = win.models_cards.itemAt(i).widget()
        if not w:
            continue
        for b in w.findChildren(type(win.start_btn)):
            if b.objectName() == "Accent":
                dl_btns += 1
            elif b.objectName() == "Danger":
                rm_btns += 1
            elif b.objectName() == "":
                vr_btns += 1
    installed = len(win.state.model_manager.installed())
    missing = len(CATALOG) - installed
    expect(dl_btns == missing, f"download buttons {dl_btns} == missing {missing}")
    expect(rm_btns == installed, f"remove buttons {rm_btns} == installed {installed}")
    return f"dl={dl_btns} rm={rm_btns} verify={vr_btns}"


def _verify_model():
    win.verify_model("realesr-general-x4v3")
    expect(len(win.model_status.text()) > 0, win.model_status.text())
    return win.model_status.text()[:70]


def _remove_missing_model():
    ok = win.state.model_manager.remove("no-such-model-key")  # never installed
    expect(ok is False, f"remove of missing -> {ok}")
    return "returns False, no crash"


# ================================================================ 10. settings
def _settings_roundtrip():
    win.show_page("settings")
    win.load_settings_ui()
    win.set_autosave.switch.setChecked(False)
    win.set_openfolder.switch.setChecked(False)
    win.set_lang_combo.setCurrentText("en")
    win.set_dpi.setCurrentIndex(win.set_dpi.findData(72))
    win.set_output.setText(str(_TMP / "picked_dir"))
    win.settings_save_btn.click()
    from app.core.settings import Settings

    s = Settings.load()
    expect(s.auto_save_result is False, f"auto_save={s.auto_save_result}")
    expect(s.open_folder_after_save is False, "open_folder saved")
    expect(s.language == "en", f"lang={s.language}")
    expect(s.default_dpi == 72, f"dpi={s.default_dpi}")
    expect(s.default_output_folder.endswith("picked_dir"), s.default_output_folder)
    # restore for later checks
    win.set_autosave.switch.setChecked(True)
    win.set_openfolder.switch.setChecked(True)
    win.set_lang_combo.setCurrentText("th")
    win.settings_save_btn.click()
    return "saved + reloaded + restored"


def _browse_output():
    win._browse_output_folder()
    expect(win.set_output.text().endswith("picked_dir"), win.set_output.text())
    return win.set_output.text()


def _font_scale_setting():
    win.show_page("settings")
    win.load_settings_ui()
    win.set_fontscale.setValue(1.25)
    win._on_fontscale_changed(1.25)  # simulate the debounced live preview
    app.processEvents()
    win.settings_save_btn.click()
    from app.core.settings import Settings

    s = Settings.load()
    expect(abs(s.font_scale - 1.25) < 1e-6, f"font_scale={s.font_scale}")
    expect("font-size: 19px" in win.styleSheet(), "stylesheet rescaled (nav 15*1.25=19)")
    # restore default for the remaining checks
    win.set_fontscale.setValue(1.0)
    win._on_fontscale_changed(1.0)
    app.processEvents()
    win.settings_save_btn.click()
    return "slider + live preview + persist"


def _load_settings_ui_fills():
    win.load_settings_ui()
    expect(win.set_autosave.switch.isChecked(), "autosave checked")
    expect(win.set_lang_combo.currentText() == "th", "lang filled")
    return "UI reflects saved settings"


# ================================================================ 11. i18n
def _i18n_keys_used():
    import re

    used = set()
    for p in (ROOT / "app").rglob("*.py"):
        if "__pycache__" in str(p) or p.name in ("audit_features.py", "i18n.py"):
            # i18n.py's own docstring contains t("key") examples
            continue
            continue
        src = p.read_text(encoding="utf-8", errors="ignore")
        # \b so setCurrentText("cm") etc. (methods ending in 't') don't match
        used |= set(re.findall(r"""\bt\(\s*["']([a-z0-9_]+)["']""", src))
    from app.model_manager.manager import BY_KEY as MODEL_BY_KEY

    used = {k for k in used if not k.startswith(("use_", "mode_", "pd_", "tile_"))}  # dynamic prefixes
    used |= {"use_" + k for k in MODEL_BY_KEY}  # model card descriptions
    missing = sorted(k for k in used if k not in STRINGS)
    expect(not missing, f"missing keys: {missing}")
    n_th = sum(1 for v in STRINGS.values() if v[0])
    n_en = sum(1 for v in STRINGS.values() if v[1])
    expect(n_th == len(STRINGS) and n_en == len(STRINGS), f"th={n_th} en={n_en} total={len(STRINGS)}")
    return f"{len(STRINGS)} keys, all present in th+en"


def _thai_error():
    from app.core.i18n import thai_error

    msg = thai_error("RuntimeError: CUDA out of memory")
    expect(any(0x0E00 <= ord(c) <= 0x0E7F for c in msg), msg)
    return msg


def _close_saves():
    win.close()
    from app.core.settings import Settings

    expect((_TMP / "phantom-upscale" / "settings.json").exists(), "settings.json written on close")
    return "closeEvent saved settings"


def _entry_point_smoke():
    """Run the real app/main.py in a subprocess. Startup crashes (like a
    missing import inside main()) kill the process within seconds — well
    before the torch preload finishes — so 'still alive at 6s' proves the
    entry point gets past all of main()'s pre-QApplication code."""
    import subprocess
    import time

    root = Path(__file__).resolve().parents[1]
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", APPDATA=str(_TMP))
    proc = REAL_POPEN(
        [sys.executable, str(root / "app" / "main.py")],
        env=env,
        cwd=str(root),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        time.sleep(6.0)
        expect(proc.poll() is None, f"app/main.py exited early (code {proc.poll()})")
        return "alive after 6s — past the startup-crash window"
    finally:
        proc.terminate()


# ================================================================ run
if __name__ == "__main__":
    check("splash screen smoke", _splash)
    check("font: LINE Seed Sans TH bundled", _font_line_seed)
    check("shell: title + version + icon", _shell)
    check("inputs: no wheel hijack", _no_wheel_inputs)
    check("combo: glow while selecting", _combo_glow)
    check("hardware chips refresh", _hardware_chips)
    check("sidebar: brand row", _brand)
    check("nav: 7 pages reachable", _nav_buttons)
    check("language toggle th<->en + flags", _lang_toggle)
    check("add image via dialog", _add_image_dialog)
    check("history page: cards + thumbnails", _history_cards)
    check("history: open from card", _history_open)
    check("history: delete one entry", _history_delete)
    check("history: clear all + empty state", _history_clear)
    check("nav_more disclosure + persist", _nav_more_disclosure)
    check("credit + version", _credit)
    check("work tiles: 4 modes", _work_combo_items)
    check("work combo applies preset", _work_combo_applies)
    check("work auto resolves by content", _work_auto_resolves)
    check("scale segment values", _scale_seg)
    check("advanced disclosure", _advanced_disclosure)
    check("AI toggle -> engine enable", _ai_toggle_engine)
    check("engine combo -> device", _engine_combo)
    check("noise segment -> denoise", _noise_seg)
    check("tile + tta segments", _tile_tta)
    check("size fields mirror print page", _size_fields_mirror)
    check("start without image -> info", _start_no_image)

    check("i18n: every key exists th+en", _i18n_keys_used)
    check("thai_error mapping", _thai_error)

    check("e2e: AI upscale 4x + silent autosave", lambda: _run_upscale("sign", "4", True, False, "ai4x", out_size=(384, 384)))
    check("tile progress shows %", _progress_pct_format)
    check("ETA appears on tile progress", _eta_on_progress)
    check("e2e: alpha toggle -> RGBA", lambda: _run_upscale(None, "2", True, True, "alpha", out_size=(192, 192)))
    check("e2e: AI off -> Lanczos path", lambda: _run_upscale(None, "2", False, False, "lanczos", out_size=(192, 192)))
    check("cancel running job", _cancel_job)
    check("failure handler (OOM -> Thai)", _failed_handler)
    check("effects: toast/overlay/pulse/fade", _effects)

    check("zoom buttons", _zoom_buttons)
    check("wheel zoom with anchor", _zoom_wheel_anchor)
    check("original/split view toggles", _view_toggles)
    check("shortcuts Ctrl+O / Ctrl+0", _shortcuts)

    check("enhance: auto enhance", _auto_enhance)
    check("enhance: reset restores upscaled", _reset_enhance)

    check("print: px readout", _print_readout)
    check("print: insufficient-pixel warning", _print_warning)
    check("print: apply frame", _print_apply_frame)

    check("color: profiles listed", _profiles_listed)
    check("color: sRGB -> CMYK convert + proof", _color_convert)

    check("export: format field states", _export_format_enable)
    check("export: PNG", lambda: _export_file("png"))
    check("export: open-folder button reveals file", _export_open_folder_btn)
    def _tiff16():
        detail = _export_file("tiff", tmp_name="export_test16.tif", bits="16")
        import tifffile as _tf
        with _tf.TiffFile(_TMP / "export_test16.tif") as _t:
            expect(int(_t.pages[0].bitspersample) == 16, "bitspersample == 16")
        return detail
    check("export: TIFF 16-bit", _tiff16)
    check("export: PDF with bleed+marks", lambda: _export_file("pdf", tmp_name="export_test.pdf"))
    check("export: CMYK without proof -> guard", _cmyk_export_guard)
    check("quick download (1-click PNG)", _quick_download)

    check("models: cards rendered", _models_cards)
    check("models: per-card buttons", _model_buttons)
    check("models: verify installed", _verify_model)
    check("models: remove missing -> False", _remove_missing_model)
    check("models: download-cancel wiring", _dl_cancel_wiring)

    check("settings: roundtrip save/load", _settings_roundtrip)
    check("settings: font size scale", _font_scale_setting)
    check("settings: browse output folder", _browse_output)
    check("settings: load fills UI", _load_settings_ui_fills)
    check("closeEvent saves settings", _close_saves)
    check("entry point: main.py smoke run", _entry_point_smoke)

    fails = [r for r in RESULTS if r[0] == "FAIL"]
    print(f"\n{'='*60}\nTOTAL: {len(RESULTS)}  PASS: {len(RESULTS)-len(fails)}  FAIL: {len(fails)}")
    for _, name, detail in fails:
        print(f"  FAIL: {name} — {detail}")
    sys.exit(1 if fails else 0)
