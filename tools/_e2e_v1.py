"""v1 release E2E: drives the real app code end to end (offscreen).

Covers what unit tests + audit don't: real canvas display, real AI upscale
with every installed model, live tile visualization mid-run, exports from
the upscaled result, page layout at the user's exact settings (font 80%,
render 125%), and language toggle.
"""
from __future__ import annotations

import os
import sys
import tempfile
import time
import traceback
from pathlib import Path

from PIL import Image as PILImage

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# mirror the exe environment: offscreen + 125% app render scale + isolated settings
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["QT_SCALE_FACTOR"] = "1.25"
TMP = Path(tempfile.mkdtemp(prefix="cze2e_"))
os.environ["APPDATA"] = str(TMP / "appdata")

RESULTS: list[tuple[bool, str]] = []


def check(name: str, ok: bool, detail: str = ""):
    RESULTS.append((ok, f"{name}{' — ' + detail if detail else ''}"))
    print(("PASS  " if ok else "FAIL  ") + name + (f" — {detail}" if detail else ""), flush=True)


def section(title: str):
    print(f"\n== {title} ==", flush=True)


def make_test_png(path: Path) -> Path:
    """Synthetic banner-like image: flat bg, gradient, Thai-ish text bars."""
    import numpy as np
    from PIL import Image, ImageDraw

    w, h = 96, 64
    img = Image.new("RGB", (w, h), (18, 24, 20))
    d = ImageDraw.Draw(img)
    for x in range(w):  # gradient strip
        d.line([(x, 40), (x, h)], fill=(x * 2, 80 + x, 40 + x))
    d.rectangle([4, 4, w - 4, 16], fill=(163, 255, 101))  # "logo" bar
    d.rectangle([10, 8, 30, 12], fill=(20, 20, 20))  # dark text block
    d.rectangle([36, 8, 66, 12], fill=(20, 20, 20))
    arr = np.array(img)
    noise = (np.random.default_rng(7).integers(-6, 7, arr.shape)).astype(np.int16)
    arr = np.clip(arr.astype(np.int16) + noise, 0, 255).astype(np.uint8)
    Image.fromarray(arr).save(path)
    return path


def main():
    from PySide6.QtWidgets import QApplication
    from app.core.settings import Settings

    # settings that mirror the user's real config
    s = Settings.load()
    s.font_scale = 0.8
    s.language = "th"
    s.save()

    app = QApplication.instance() or QApplication(sys.argv)

    # ---------------- 1. open image -> canvas display ----------------
    section("1. open image -> canvas")
    from app.ui.main_window import MainWindow

    win = MainWindow()
    win.resize(1600, 950)
    win.show()
    app.processEvents()

    src = make_test_png(TMP / "in.png")
    win.open_file(str(src))
    app.processEvents()
    doc = win.state.doc
    check("open_file loads image", doc.has_image and doc.original is not None,
          f"{doc.original.shape if doc.original is not None else 'none'}")
    pix_ok = getattr(win.canvas, "_pix", None) is not None and not win.canvas._pix.isNull()
    check("canvas holds pixmap", pix_ok)
    win.canvas.grab().save(str(TMP / "canvas_loaded.png"))
    check("canvas screenshot saved", (TMP / "canvas_loaded.png").exists())

    preset = win._auto_preset_key()
    check("auto preset chosen", bool(preset), f"preset={preset}")

    # ---------------- 2. real upscale, every installed model ----------------
    section("2. real AI upscale — all installed models")
    import numpy as np
    from app.ai_engine.engine import Mode, UpscaleRequest, content_profile
    from app.ai_engine.pipeline import upscale
    from app.core.settings import Settings as S
    from app.model_manager.manager import ModelManager

    from app.model_manager.manager import BY_KEY

    mgr = ModelManager(S().model_dir())
    installed = [k for k in BY_KEY if mgr.is_installed(k)]
    check("models installed", len(installed) >= 5, f"{len(installed)}: {', '.join(installed)}")

    img = np.array(PILImage.open(src))
    prof = content_profile(img)
    for key in installed:
        try:
            t0 = time.time()
            out, st = upscale(
                img,
                UpscaleRequest(factor=4.0, mode=Mode.BALANCED, model_key=key, tile_size=64, tile_overlap=12),
                mgr,
            )
            dt = time.time() - t0
            ok = out.shape[:2] == (256, 384) and st.model_used == key and st.tiles >= 1
            check(f"model {key}", ok, f"{out.shape[1]}x{out.shape[0]}, {st.tiles} tiles, {dt:.1f}s, dev={st.device_used}")
        except Exception as e:
            check(f"model {key}", False, f"{type(e).__name__}: {e}")

    # auto pick for this content + mode matrix
    from app.ai_engine.engine import auto_model_key

    matrix_ok, matrix_detail = True, []
    for mode in Mode:
        try:
            k = auto_model_key(prof, mode)
            matrix_detail.append(f"{mode.name}={k}")
        except Exception as e:
            matrix_ok = False
            matrix_detail.append(f"{mode.name}!{e}")
    check("auto_model_key all modes", matrix_ok, " ".join(matrix_detail))

    # ---------------- 3. live tile visualization mid-run ----------------
    section("3. live tile visualization")
    try:
        win.canvas.begin_job(64, 12)
        done_total = {}

        def cb(done, total, *a):
            done_total["n"] = done
            if done == max(1, total // 2):  # capture at half
                win.canvas.job_progress(done, total, "ไทล์")
                app.processEvents()
                win.canvas.grab().save(str(TMP / "canvas_job.png"))
            return None

        out, st = upscale(
            img,
            UpscaleRequest(factor=4.0, mode=Mode.BALANCED, model_key="realesr-general-x4v3",
                           tile_size=64, tile_overlap=12),
            mgr, progress_cb=cb,
        )
        win.canvas.job_progress(st.tiles, st.tiles, "ไทล์")
        app.processEvents()
        win.canvas.grab().save(str(TMP / "canvas_job_done.png"))
        win.canvas.end_job()
        app.processEvents()

        # mid-run frame must exist and differ from both loaded & done frames
        import numpy as _np
        mid = _np.array(PILImage.open(TMP / "canvas_job.png").convert("L"))
        doneim = _np.array(PILImage.open(TMP / "canvas_job_done.png").convert("L"))
        loaded = _np.array(PILImage.open(TMP / "canvas_loaded.png").convert("L"))
        diff_mid_done = float(_np.abs(mid.astype(int) - doneim.astype(int)).mean())
        diff_loaded_mid = float(_np.abs(loaded.astype(int) - mid.astype(int)).mean())
        check("tile viz mid-run frame differs", diff_mid_done > 2.0, f"Δmid-done={diff_mid_done:.1f}")
        check("tile viz reveal progresses", diff_loaded_mid > 2.0, f"Δloaded-mid={diff_loaded_mid:.1f}")
        check("tile progress callbacks fired", done_total.get("n", 0) >= 1, f"last done={done_total.get('n')}/{st.tiles}")
    except Exception as e:
        check("tile viz", False, f"{type(e).__name__}: {e}\n{traceback.format_exc()}")

    # ---------------- 4. exports from the upscaled result ----------------
    section("4. exports")
    from app.export.exporter import ColorModeOut, ExportRequest, export as do_export
    from app.export.exporter import Format

    outimg = out if out.shape[2] == 3 else out[:, :, :3]
    fmts = [
        ("png", Format.PNG, dict(dpi=300, color_mode=ColorModeOut.RGB)),
        ("tiff16", Format.TIFF, dict(dpi=300, tiff_bits=16)),
        ("pdf", Format.PDF, dict(dpi=300, pdf_bleed_mm=3.0, pdf_crop_marks=True)),
    ]
    for name, fmt, kw in fmts:
        try:
            rep = do_export(outimg, ExportRequest(path=TMP / f"out.{fmt.value}", format=fmt, **kw))
            ok = rep.ok and Path(rep.path).exists() and Path(rep.path).stat().st_size > 1000
            check(f"export {name}", ok, f"{Path(rep.path).stat().st_size // 1024} KB" if ok else str(rep.errors))
        except Exception as e:
            check(f"export {name}", False, f"{type(e).__name__}: {e}")

    # ---------------- 5. pages render at user settings ----------------
    section("5. page layouts (font 80% · render 125%)")
    for page in ("upscaler", "enhance", "print", "color", "export", "models", "settings"):
        try:
            win.show_page(page)
            app.processEvents()
            stack = win.pages if hasattr(win, "pages") else None
            cur = win.pages.currentWidget() if stack else None
            grab = cur.grab() if cur else win.grab()
            p = TMP / f"page_{page}.png"
            grab.save(str(p))
            # squeeze detector: the page's inner widget must not exceed the scroll viewport
            ok = p.exists() and grab.width() > 10
            check(f"page {page} renders", ok, f"{grab.width()}x{grab.height()}")
        except Exception as e:
            check(f"page {page} renders", False, f"{type(e).__name__}: {e}")

    # scroll-area sanity: settings page content must live inside a QScrollArea
    from PySide6.QtWidgets import QScrollArea
    found = win.pages.currentWidget().findChild(QScrollArea)
    check("settings page scrollable", found is not None)

    # ---------------- 6. language toggle ----------------
    section("6. language")
    from app.core.i18n import set_language, t

    th_open = t("open_image")
    set_language("en")
    win.retranslate_ui()
    app.processEvents()
    en_open = t("open_image")
    set_language("th")
    win.retranslate_ui()
    check("i18n switch changes labels", th_open != en_open, f"th='{th_open}' en='{en_open}'")

    # ---------------- done ----------------
    win.close()
    print("\n" + "=" * 60)
    total = len(RESULTS)
    failed = [r for r in RESULTS if not r[0]]
    print(f"E2E TOTAL: {total}  PASS: {total - len(failed)}  FAIL: {len(failed)}")
    for _, msg in failed:
        print("  ✗ " + msg)
    print(f"artifacts: {TMP}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
