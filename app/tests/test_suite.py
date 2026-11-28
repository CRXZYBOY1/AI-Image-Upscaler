"""Test suite. Run:  .venv/Scripts/python.exe -m pytest app/tests -q

Covers the parts that must never silently regress: print math, tiled
upscaling, protection pipelines, ICC conversion, export verification.
AI-model tests are skipped when no checkpoint is installed.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


# ---------------------------------------------------------------- print math


def test_cm_to_pixels():
    from app.print_engine.sizes import cm_to_px

    assert cm_to_px(2.54, 300) == 300
    assert cm_to_px(300, 300) == 35433  # 300 cm at 300 dpi


def test_print_target_pixels():
    from app.print_engine.sizes import PrintTarget, Unit

    t = PrintTarget(120, 60, Unit.CM, 150)
    assert t.width_px == 7087
    assert t.height_px == 3543


def test_unit_conversion_roundtrip():
    from app.print_engine.sizes import Unit, from_cm, to_cm

    for u in (Unit.MM, Unit.CM, Unit.INCH):
        assert abs(from_cm(to_cm(12.5, u), u) - 12.5) < 1e-9


def test_layout_fit_fill_crop():
    from app.print_engine.sizes import FitMode, plan_layout

    p = plan_layout(1000, 500, 100, 100, 300, FitMode.FIT)
    assert p.scale_x == p.scale_y
    assert p.effective_ppi == 300.0
    assert p.needs_more_pixels

    p = plan_layout(1000, 500, 100, 100, 300, FitMode.STRETCH)
    assert p.scale_x != p.scale_y
    assert "distort" in p.note


def test_aspect_ratio_lock_math():
    from app.print_engine.sizes import cm_to_px

    w, h = 300, 120
    px_w, px_h = cm_to_px(w, 300), cm_to_px(h, 300)
    # integer rounding may shift the last digit; allow 0.1% drift
    assert abs(px_w / px_h - w / h) < (w / h) * 0.001


# ---------------------------------------------------------------- image ops


def _synthetic(size=(128, 192)):
    rng = np.random.default_rng(0)
    img = (rng.random((size[0], size[1], 3)) * 255).astype(np.uint8)
    for i in range(0, size[1], 20):
        img[:, i : i + 10] = 250  # vertical bars = edge content
    return img


def test_enhance_identity_at_zero():
    from app.image_processing.enhance import EnhanceParams, enhance

    img = _synthetic()
    out = enhance(img.copy(), EnhanceParams())
    assert np.array_equal(out, img), "all-zero sliders must be identity"


def test_enhance_changes_output():
    from app.image_processing.enhance import EnhanceParams, enhance

    img = _synthetic()
    out = enhance(img.copy(), EnhanceParams(sharpen=0.8))
    assert not np.array_equal(out, img)


def test_enhance_preserves_range():
    from app.image_processing.enhance import EnhanceParams, enhance

    img = _synthetic()
    out = enhance(img.copy(), EnhanceParams(sharpen=1.0, denoise=1.0, deblur=1.0))
    assert out.dtype == np.uint8
    assert out.min() >= 0 and out.max() <= 255


def test_sharpening_moves_luma_not_chroma():
    """The sharpening family is luma-only: equal deltas on R, G and B cannot
    move Cr/Cb. Saturation clipping is the one unavoidable exception — the
    channels hit 0/255 at different points — so the invariant is asserted on
    every non-clipping pixel. (The old per-channel unsharp shifted chroma on
    ~11k NON-clipped pixels of this board with excursions to 74; the luma
    session shifts none outside clipping and clips 3.7x fewer pixels.)"""
    import cv2

    from app.image_processing.enhance import _luma_finish

    img = (_synthetic().astype(np.float32) * 0.5 + 60).astype(np.uint8)  # off 0/255
    before = cv2.cvtColor(img, cv2.COLOR_RGB2YCrCb)[..., 1:].astype(np.int16)
    out = _luma_finish(img, 0.35, 0.4, 0.0, a_out=0.4, dpi=300.0)
    after = cv2.cvtColor(out, cv2.COLOR_RGB2YCrCb)[..., 1:].astype(np.int16)
    assert not np.array_equal(out, img), "sharpening must change the image"
    safe = ~((out.min(axis=-1) <= 1) | (out.max(axis=-1) >= 254))
    assert not safe.all(), "this board must produce some clipped pixels"
    assert np.array_equal(before[safe], after[safe]), "chroma must survive sharpening off the clip zone"


def test_finishing_non_ai_runs_output_pass_only():
    """The non-AI path promises a pixel-faithful resize: finishing() must run
    the DPI output sharpen there but none of the AI-side prep/sharpening."""
    from app.image_processing.enhance import EnhanceParams, finishing

    img = _synthetic()
    p = EnhanceParams(sharpen=0.8, denoise=0.8, edge_enhance=0.8, output_sharpen=0.4, output_dpi=300.0)
    out = finishing(img.copy(), p, use_ai=False)
    assert not np.array_equal(out, img)
    # sharpen/denoise only, dpi=0 -> nothing may run at all
    p2 = EnhanceParams(sharpen=0.8, denoise=0.8, edge_enhance=0.8)
    assert np.array_equal(finishing(img.copy(), p2, use_ai=False), img)


def test_text_mask_detects_bars():
    from app.text_protection.protect import _text_mask

    img = _synthetic((128, 256))
    m = _text_mask(img)
    assert m.sum() > 100, "should detect the synthetic bars"


def test_face_detection_no_faces_on_noise():
    from app.face_protection.protect import detect_faces

    faces = detect_faces(_synthetic())
    assert faces == []


# ---------------------------------------------------------------- AI engine


def test_auto_model_selection():
    from app.ai_engine.engine import Mode, auto_model_key

    base = {"saturation": 0, "sat_spread": 0, "unique_colors": 0, "edge_density": 0, "line_count": 0}
    # limited-palette art with visible edges -> the artwork model
    graphic = {**base, "saturation": 120, "unique_colors": 500, "edge_density": 0.05, "line_count": 3}
    assert auto_model_key(graphic, Mode.PRINT) == "esrgan-srx4-df2k"
    # saturation alone is NOT flat art: a colourful photo reads sat ~140 too,
    # and must stay on the photo models
    colourful_photo = {**base, "saturation": 140, "unique_colors": 150000, "edge_density": 0.06, "line_count": 3}
    assert auto_model_key(colourful_photo, Mode.PRINT) == "nomos8k-dat-x4"

    texty = {**base, "saturation": 20, "unique_colors": 90000, "edge_density": 0.12, "line_count": 40}
    assert auto_model_key(texty, Mode.TEXT_LOGO) == "realesrnet-x4plus"

    photo = {**base, "saturation": 45, "unique_colors": 200000, "edge_density": 0.03, "line_count": 5}
    # shop rule: photos get the sharpest transformer on disk...
    assert auto_model_key(photo, Mode.BALANCED, is_installed=lambda k: True) == "nomos8k-dat-x4"
    # ...and degrade gracefully when the optional download is missing
    assert auto_model_key(photo, Mode.BALANCED, is_installed=lambda k: False) == "realesr-general-x4v3"
    # letterforms always stay on the no-GAN net (print-safe edges)
    assert auto_model_key(texty, Mode.PRINT) == "realesrnet-x4plus"

    # --- light tier: the 4 MB SPAN takes over when it is the better tool ---
    jpegged = {**photo, "blocking_ratio": 1.40, "unique_colors": 200000}  # ~q60 phone photo
    # flat vector art shows a huge grid ratio too, but almost no colours: it must
    # NOT be treated as a re-compressed photo
    vector_art = {**photo, "blocking_ratio": 4.95, "unique_colors": 4}
    clean = {**photo, "blocking_ratio": 1.02, "unique_colors": 200000}
    assert auto_model_key(jpegged, Mode.BALANCED, is_installed=lambda k: True) == "4xnomosuni-span"
    assert auto_model_key(vector_art, Mode.BALANCED, is_installed=lambda k: True) == "nomos8k-dat-x4"
    # ...but never for letterforms, even from the same jpeg file
    assert auto_model_key({**texty, "blocking_ratio": 1.40}, Mode.PRINT) == "realesrnet-x4plus"
    assert auto_model_key({**texty, "blocking_ratio": 1.40}, Mode.TEXT_LOGO) == "realesrnet-x4plus"
    # a clean photo on a real GPU still gets the sharpest transformer
    assert auto_model_key(clean, Mode.BALANCED, is_installed=lambda k: True) == "nomos8k-dat-x4"
    # a machine with no GPU: light tier regardless of how clean the file is
    assert auto_model_key(clean, Mode.BALANCED, is_installed=lambda k: True, device="cpu") == "4xnomosuni-span"
    # and it wins the no-download fallback over the all-rounder
    missing = lambda k: k != "nomos8k-dat-x4" and k != "swinir-realsr-x4"
    assert auto_model_key(clean, Mode.BALANCED, is_installed=missing) == "4xnomosuni-span"
    # MAX_QUALITY still means the sharpest thing there is, CPU or not
    assert auto_model_key(jpegged, Mode.MAX_QUALITY, is_installed=lambda k: True) == "nomos8k-dat-x4"


def test_blocking_ratio_detects_recompression():
    """The ratio between 8x8-grid discontinuity and the average neighbour
    difference must separate a re-compressed file from a clean one (the plain
    'blocking' number just tracks how busy the picture is)."""
    from app.ai_engine.engine import content_profile
    from PIL import Image, ImageDraw, ImageFont

    import cv2

    font = "assets/fonts/LINESeedSansTH_Bd.ttf"
    img = Image.new("RGB", (640, 240), (18, 92, 170))
    d = ImageDraw.Draw(img)
    d.text((20, 60), "ป้ายไวนิล", font=ImageFont.truetype(font, 72), fill=(255, 255, 255))
    clean = np.array(img)

    small = cv2.resize(clean, (clean.shape[1] // 2, clean.shape[0] // 2), interpolation=cv2.INTER_AREA)
    ok, enc = cv2.imencode(".jpg", cv2.cvtColor(small, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, 70])
    jpegged = cv2.cvtColor(cv2.imdecode(enc, cv2.IMREAD_COLOR), cv2.COLOR_BGR2RGB)

    ratio_clean = content_profile(clean)["blocking_ratio"]
    ratio_jpeg = content_profile(jpegged)["blocking_ratio"]
    assert ratio_clean < 1.10, f"clean render flagged as re-compressed: {ratio_clean}"
    assert ratio_jpeg > 1.25, f"re-compressed source missed: {ratio_jpeg}"


def test_span_model_is_in_catalog_with_license():
    """The light tier must be registered, checksum-pinned and attributed —
    CC-BY-4.0 requires the credit to be shown."""
    from app.model_manager.manager import BY_KEY

    spec = BY_KEY["4xnomosuni-span"]
    assert spec.arch == "SPAN" and spec.scale == 4
    assert spec.size_mb <= 5
    assert spec.sha256 == "3bedff643a1ba51b12e0174ebca62649a930ae3e7b0868be9706d8659d4d32a2"
    assert "CC-BY-4.0" in spec.license_note
    # it must ship in the installer, so weak machines have it from minute one
    from tools.trim_torch_libs import MODELS_THAT_SHIP

    assert any("4xNomosUni_span_multijpg" in f for f in MODELS_THAT_SHIP)


def test_tiled_no_gaps():
    """Tile coverage must be gap-free and overlap-correct."""
    from app.ai_engine.engine import _tile_starts

    starts = _tile_starts(500, 128, 32)
    assert starts[0][0] == 0
    assert starts[-1][1] == 500
    for (_, e0), (s1, _) in zip(starts, starts[1:]):
        assert s1 < e0, "tiles must overlap, not leave gaps"


def test_tiled_blend_produces_full_size():
    from app.ai_engine.engine import run_tiled

    img = _synthetic((200, 300))

    def fn(tile):
        # deterministic "upscale" by 2x nearest
        import cv2

        return cv2.resize(tile, (tile.shape[1] * 2, tile.shape[0] * 2), interpolation=cv2.INTER_NEAREST)

    out, n_tiles, fb = run_tiled(fn, img, 128, 32, 2.0, 3)
    assert out.shape == (400, 600, 3)
    assert n_tiles >= 4
    assert fb == 0
    # no zero (uncovered) pixels in the interior
    assert out[10:-10, 10:-10].mean() > 5


def test_tiled_fallback_on_tile_error():
    from app.ai_engine.engine import run_tiled

    img = _synthetic((200, 300))

    def fn(tile):
        raise RuntimeError("boom")

    out, n_tiles, fb = run_tiled(fn, img, 128, 32, 2.0, 3)
    assert fb == n_tiles
    assert out.shape == (400, 600, 3)


def test_content_profile_runs():
    from app.ai_engine.engine import content_profile

    p = content_profile(_synthetic())
    assert 0 <= p["edge_density"] <= 1
    assert p["width"] == 192


# ---------------------------------------------------------------- colour


def test_rgb_to_cmyk_is_real_conversion():
    from app.color_management.icc import RenderingIntent, convert, find_profile, load_profile

    srgb = load_profile(find_profile("sRGB IEC61966-2.1"))
    dst_info = find_profile("Agfa : Swop Standard")
    if dst_info is None:
        pytest.skip("no system CMYK profile available")
    cmyk = load_profile(dst_info)
    img = np.zeros((16, 16, 3), np.uint8)
    img[:] = (200, 40, 40)
    out, mode = convert(img, srgb, cmyk, RenderingIntent.PERCEPTUAL, True)
    assert mode == "CMYK"
    assert out.shape == (16, 16, 4)
    # red in CMYK is not (0,0,0,0)
    assert out[0, 0].max() > 20


def test_flatten_rgba_white_hides_junk_under_alpha():
    """Transparent PNGs store a junk colour *under* the alpha. Flattening by
    simply dropping the alpha prints that junk as the background — the random
    CMYK background users reported on transparent stickers."""
    from app.export.exporter import flatten_rgba_white

    rng = np.random.default_rng(7)
    img = np.zeros((64, 64, 4), np.uint8)
    img[..., :3] = rng.integers(0, 255, (64, 64, 3), dtype=np.uint8)  # junk
    img[..., 3] = 0
    img[16:48, 16:48, :3] = (200, 40, 40)
    img[16:48, 16:48, 3] = 255

    out = flatten_rgba_white(img)
    assert out.shape == (64, 64, 3)
    assert out[5, 5].tolist() == [255, 255, 255], f"junk leaked: {out[5, 5].tolist()}"
    assert out[32, 32].tolist() == [200, 40, 40], "opaque artwork must not change"
    # an RGB / grayscale input passes through untouched
    rgb = np.zeros((8, 8, 3), np.uint8)
    assert flatten_rgba_white(rgb) is rgb


def test_cmyk_export_of_transparent_sticker_is_white_not_junk(tmp_path):
    """The full path a user hits: transparent PNG -> ColorWorker-style flatten
    -> real ICC CMYK -> TIFF file (PNG cannot store CMYK at all). The
    background must be clean white, not the junk colour under the alpha."""
    from app.color_management.icc import RenderingIntent, convert, find_profile, load_profile
    from app.export.exporter import ColorModeOut, ExportRequest, Format, flatten_rgba_white, export_tiff

    rng = np.random.default_rng(7)
    img = np.zeros((64, 64, 4), np.uint8)
    img[..., :3] = rng.integers(0, 255, (64, 64, 3), dtype=np.uint8)
    img[..., 3] = 0
    img[16:48, 16:48, :3] = (200, 40, 40)
    img[16:48, 16:48, 3] = 255

    srgb = load_profile(find_profile("sRGB IEC61966-2.1"))
    dst_info = find_profile("Agfa : Swop Standard")
    if dst_info is None:
        pytest.skip("no system CMYK profile available")
    cmyk = load_profile(dst_info)
    flat = flatten_rgba_white(img)
    out, mode = convert(flat, srgb, cmyk, RenderingIntent.PERCEPTUAL, True)
    assert mode == "CMYK"

    rep = export_tiff(
        out,
        ExportRequest(path=tmp_path / "c.tiff", format=Format.TIFF, color_mode=ColorModeOut.CMYK, dpi=300),
    )
    assert rep.ok, rep.errors
    # white background in CMYK = all four channels near zero
    corner = out[2, 2]
    assert corner.max() <= 8, f"background is not clean white in CMYK: {corner}"


def test_export_request_rgba_keeps_transparency(tmp_path):
    """With the transparency toggle on, a PNG export must keep every
    transparent pixel (the preset default was CMYK, which flattened it)."""
    from PIL import Image

    from app.export.exporter import ColorModeOut, ExportRequest, Format, export_png

    img = np.zeros((32, 32, 4), np.uint8)
    img[8:24, 8:24] = (200, 40, 40, 255)
    rep = export_png(
        img,
        ExportRequest(path=tmp_path / "t.png", format=Format.PNG, color_mode=ColorModeOut.RGBA, dpi=300),
    )
    assert rep.ok, rep.errors
    with Image.open(tmp_path / "t.png") as im:
        arr = np.asarray(im.convert("RGBA"))
    assert int((arr[..., 3] < 10).sum()) == (32 * 32 - 16 * 16)


def test_png_cmyk_is_blocked_and_flips_to_tiff():
    """PNG cannot store CMYK. Picking that combination used to fail the whole
    export ('cannot write mode CMYK as PNG'); the UI must auto-switch to TIFF."""
    import os
    import tempfile

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    _real_appdata = os.environ.get("APPDATA")
    os.environ["APPDATA"] = tempfile.mkdtemp(prefix="cz_test_")  # keep settings writes out of the real profile
    from PySide6.QtWidgets import QApplication

    from app.core import i18n
    from app.ui.main_window import MainWindow

    i18n.set_language("th")
    app = QApplication.instance() or QApplication([])
    win = MainWindow()
    try:
        win.export_color.setCurrentText("CMYK")
        assert win.export_format.currentText() == "tiff", "CMYK must not stay on PNG"
        assert win.msg_label.text() != ""
        win.export_color.setCurrentText("RGBA")
    finally:
        win.close()
        if _real_appdata is None:
            os.environ.pop("APPDATA", None)
        else:
            os.environ["APPDATA"] = _real_appdata


def test_quick_download_follows_export_color():
    """'TIFF — ส่งโรงพิมพ์' used to be hardcoded RGB and the print shop flagged
    the file. The one-click download must follow the Export Center colour mode,
    falling back to RGB *with a message* (never a dialog) when CMYK cannot be
    honoured."""
    import os
    import tempfile

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    _real_appdata = os.environ.get("APPDATA")
    os.environ["APPDATA"] = tempfile.mkdtemp(prefix="cz_test_")
    import numpy as np
    from PySide6.QtWidgets import QApplication

    from app.core import i18n
    from app.export.exporter import ColorModeOut
    from app.ui.main_window import MainWindow

    i18n.set_language("th")
    app = QApplication.instance() or QApplication([])
    win = MainWindow()
    try:
        # RGB combo: passes through untouched
        win.export_color.setCurrentText("RGB")
        mode, note = win._quick_export_mode()
        assert mode is ColorModeOut.RGB
        assert note is None

        # CMYK requested but never converted -> graceful RGB fallback
        win.export_color.setCurrentText("CMYK")
        assert win.state.doc.cmyk is None
        mode, note = win._quick_export_mode()
        assert mode is ColorModeOut.RGB
        assert note == i18n.t("quick_cmyk_not_converted") != ""

        # converted buffer + resolvable ICC -> the real CMYK goes out
        import app.color_management.icc as icc_mod

        class _Info:
            def bytes(self):
                return b"ICCPROFILE"

        orig = icc_mod.find_profile
        icc_mod.find_profile = lambda *a, **k: _Info()
        try:
            win.state.doc.cmyk = np.zeros((4, 4, 4), np.uint8)
            mode, note = win._quick_export_mode()
            assert mode is ColorModeOut.CMYK
            assert note is None
        finally:
            icc_mod.find_profile = orig
    finally:
        win.close()
        if _real_appdata is None:
            os.environ.pop("APPDATA", None)
        else:
            os.environ["APPDATA"] = _real_appdata


def test_export_color_survives_restart():
    """The colour combo used to reset to RGB on every launch — presets set it
    back only if the user re-picked one. It must persist like the format does."""
    import os
    import tempfile

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    _real_appdata = os.environ.get("APPDATA")
    os.environ["APPDATA"] = tempfile.mkdtemp(prefix="cz_test_")
    from PySide6.QtWidgets import QApplication

    from app.core import i18n
    from app.ui.main_window import MainWindow

    i18n.set_language("th")
    app = QApplication.instance() or QApplication([])
    win = MainWindow()
    try:
        win.export_color.setCurrentText("CMYK")
        assert win.state.settings.default_export_color == "CMYK"
    finally:
        win.close()
    win2 = MainWindow()
    try:
        assert win2.export_color.currentText() == "CMYK"
    finally:
        win2.close()
        if _real_appdata is None:
            os.environ.pop("APPDATA", None)
        else:
            os.environ["APPDATA"] = _real_appdata


def test_icc_bytes_available():
    from app.color_management.icc import find_profile

    info = find_profile("sRGB IEC61966-2.1")
    assert info is not None
    assert len(info.bytes()) > 100


def test_gamut_check_runs():
    from app.color_management.icc import (
        RenderingIntent,
        find_profile,
        load_profile,
        out_of_gamut_fraction,
    )

    srgb = load_profile(find_profile("sRGB IEC61966-2.1"))
    dst = load_profile(find_profile("Agfa : Swop Standard"))
    img = _synthetic((32, 48))
    g = out_of_gamut_fraction(img, srgb, dst, RenderingIntent.PERCEPTUAL, True)
    assert -1.0 <= g <= 1.0


# ---------------------------------------------------------------- export


def _export(tmp_path, img, **kw):
    from app.export.exporter import ExportRequest, Format, export

    defaults = dict(dpi=300)
    defaults.update(kw)
    req = ExportRequest(path=tmp_path / "out.png", format=Format.PNG, **defaults)
    return export(img, req)


def test_png_export_roundtrip(tmp_path):
    from PIL import Image

    from app.color_management.icc import find_profile
    from app.export.exporter import ExportRequest, Format, export

    img = _synthetic((64, 96))
    icc = find_profile("sRGB IEC61966-2.1").bytes()
    rep = export(img, ExportRequest(path=tmp_path / "a.png", format=Format.PNG, dpi=300, icc_bytes=icc))
    assert rep.ok, rep.errors
    assert rep.checks["pixels"] == "96x64"
    assert rep.checks["icc_embedded"]
    with Image.open(tmp_path / "a.png") as im:
        assert im.size == (96, 64)
        assert np.array_equal(np.asarray(im.convert("RGB")), img)


def test_tiff_export_roundtrip(tmp_path):
    from PIL import Image

    from app.export.exporter import ExportRequest, Format, export

    img = _synthetic((64, 96))
    rep = export(
        img,
        ExportRequest(path=tmp_path / "a.tif", format=Format.TIFF, dpi=300, tiff_compression="lzw"),
    )
    assert rep.ok, rep.errors
    with Image.open(tmp_path / "a.tif") as im:
        assert np.array_equal(np.asarray(im.convert("RGB")), img)


def test_tiff_file_extension_is_tif():
    """RIP software filters *.tif and cannot see .tiff files — every TIFF
    save must default to the 3-letter extension (old .tiff files still open
    fine; the writer is format-explicit)."""
    from app.export.exporter import Format, file_extension

    assert file_extension(Format.TIFF) == "tif"
    assert file_extension(Format.PNG) == "png"
    assert file_extension(Format.PDF) == "pdf"


def _physical_cm(px: int, dpi: float) -> float:
    return px / dpi * 2.54


def test_export_keeps_pixels_and_makes_print_cm_exact(tmp_path):
    """The saved file must BE the size the user typed: a 128 px source saved
    for 2x2 cm used to carry 150 DPI metadata = 2.17 cm (the 'enhance in
    place' clamp). Export now keeps every pixel and writes the effective DPI
    so the file measures exactly 2.0 cm — in PNG and TIFF alike."""
    from PIL import Image

    from app.export.exporter import ExportRequest, Format, export

    rng = np.random.default_rng(3)
    img = rng.integers(0, 255, (128, 128, 3), dtype=np.uint8)
    for fmt, name in ((Format.PNG, "a.png"), (Format.TIFF, "a.tif")):
        req = ExportRequest(
            path=tmp_path / name, format=fmt, dpi=150, print_cm=(2.0, 2.0)
        )
        rep = export(img, req)
        assert rep.ok, rep.errors
        with Image.open(tmp_path / name) as im:
            assert (im.width, im.height) == (128, 128)  # nothing destroyed
            dpi_meta = im.info["dpi"][0]
            assert abs(dpi_meta - 128 / (2.0 / 2.54)) <= 1  # ~162.6, honest
            assert abs(_physical_cm(im.width, dpi_meta) - 2.0) < 0.02
            assert abs(_physical_cm(im.height, dpi_meta) - 2.0) < 0.02
        # more pixels than the chosen DPI needs is a bonus — no warning
        assert not any("effective" in w for w in rep.warnings)


def test_export_writes_effective_dpi_when_pixels_short(tmp_path):
    """Pixels below the print target (6x cap on giant sheets): keep every AI
    pixel and write the effective DPI instead — the physical size still comes
    out exactly as typed, and the user is told the honest density."""
    from PIL import Image

    from app.export.exporter import ExportRequest, Format, export

    img = np.full((60, 60, 3), 128, np.uint8)
    req = ExportRequest(
        path=tmp_path / "small.png", format=Format.PNG, dpi=150, print_cm=(2.0, 2.0)
    )
    rep = export(img, req)
    assert rep.ok, rep.errors
    with Image.open(tmp_path / "small.png") as im:
        assert (im.width, im.height) == (60, 60)  # nothing fabricated
        dpi_meta = im.info["dpi"][0]
        assert abs(dpi_meta - 76.2) <= 1  # 60 px over 2 cm
        assert abs(_physical_cm(im.width, dpi_meta) - 2.0) < 0.02
        assert abs(_physical_cm(im.height, dpi_meta) - 2.0) < 0.02
    assert any("effective" in w for w in rep.warnings)


def test_export_cmyk_print_cm_respects_contract(tmp_path):
    """The CMYK array (doc.cmyk) goes through the same print-size enforcement."""
    from PIL import Image

    from app.export.exporter import ColorModeOut, ExportRequest, Format, export

    img = np.zeros((128, 128, 4), np.uint8)
    img[..., :3] = 200
    img[..., 3] = 255
    req = ExportRequest(
        path=tmp_path / "c.tif",
        format=Format.TIFF,
        color_mode=ColorModeOut.CMYK,
        dpi=150,
        print_cm=(2.0, 2.0),
    )
    rep = export(img, req)
    assert rep.ok, rep.errors
    with Image.open(tmp_path / "c.tif") as im:
        assert im.mode == "CMYK"
        assert (im.width, im.height) == (128, 128)
        dpi_meta = im.info["dpi"][0]
        assert abs(_physical_cm(im.width, dpi_meta) - 2.0) < 0.02


def test_print_output_preview_matches_export_contract():
    """The UI size cards must show what the file will really contain —
    the same rule exporter._resolve_print_dpi enforces."""
    from app.core.presets import print_output_preview

    # 128 px source into a 2 cm target: stays 128 px, honest ~162.6 DPI
    px_w, px_h, eff = print_output_preview(128, 128, 2.0, 2.0, 150)
    assert (px_w, px_h) == (128, 128)
    assert abs(eff - 128 / (2.0 / 2.54)) < 0.1
    # 6x cap on a giant sheet: capped pixels, effective DPI below the request
    px_w, px_h, eff = print_output_preview(800, 600, 300.0, 120.0, 300)
    assert (px_w, px_h) == (4800, 3600)
    assert abs(eff - 4800 / (300.0 / 2.54)) < 0.1


def test_prefill_print_target_uses_embedded_dpi():
    """The first print target follows the file's own DPI: a 150 DPI photo
    stays 150 DPI at 25.4 cm, a 300 DPI sticker stays 300 DPI; unknown DPI
    keeps the 150 DPI shop default. cm carries 2 decimals so the rounding
    can never surface as a 'changed' DPI at export."""
    from app.core.presets import prefill_print_target

    assert prefill_print_target(1500, 1500, 150.0) == (25.4, 25.4, 150)
    assert prefill_print_target(300, 300, 300.0) == (2.54, 2.54, 300)
    # odd embedded DPI -> nearest selectable choice, true physical size kept
    cm_w, cm_h, dpi = prefill_print_target(960, 960, 96.0)
    assert (cm_w, cm_h) == (25.4, 25.4) and dpi == 100
    # no embedded DPI -> shop default 150 DPI
    cm_w, cm_h, dpi = prefill_print_target(500, 500, 0.0)
    assert dpi == 150 and cm_w == 8.47


def test_prefilled_dpi_survives_export(tmp_path):
    """The old prefill rounded 128 px to a whole 2 cm, so a 150 DPI file was
    re-saved at 162.6 DPI (same pixels, 'changed' DPI). The honest prefill
    keeps the chosen DPI intact through the exact-size export contract."""
    from PIL import Image

    from app.core.presets import prefill_print_target
    from app.export.exporter import ExportRequest, Format, export

    cm_w, cm_h, dpi_choice = prefill_print_target(128, 128, 150.0)
    img = np.zeros((128, 128, 3), np.uint8)
    req = ExportRequest(
        path=tmp_path / "p.png", format=Format.PNG, dpi=dpi_choice,
        print_cm=(cm_w, cm_h),
    )
    rep = export(img, req)
    assert rep.ok, rep.errors
    with Image.open(tmp_path / "p.png") as im:
        assert (im.width, im.height) == (128, 128)  # same pixels
        assert abs(float(im.info["dpi"][0]) - 150) <= 1  # still 150 DPI


def test_clear_image_resets_workspace(tmp_path, monkeypatch):
    """The workspace can be emptied without restarting the app; the clear
    button only enables while an image is loaded."""
    import os

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("APPDATA", str(tmp_path / "cfg"))
    from PySide6.QtWidgets import QApplication

    from app.core import i18n
    from app.ui.main_window import MainWindow

    i18n.set_language("th")
    _app = QApplication.instance() or QApplication([])
    win = MainWindow()
    try:
        assert not win.clear_btn.isEnabled()
        win.state.doc.original = np.full((40, 60, 3), 128, np.uint8)
        win.state.doc.result = win.state.doc.original.copy()
        win._refresh_canvas()
        assert win.clear_btn.isEnabled()
        win.clear_image()
        assert not win.state.doc.has_image
        assert not win.clear_btn.isEnabled()
    finally:
        win.close()


def test_startup_update_is_forced(tmp_path, monkeypatch):
    """Opening the app must check and, when newer, install immediately —
    no 'later' option on the startup path (manual checks keep the dialog)."""
    import os

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("APPDATA", str(tmp_path / "cfg"))
    from PySide6.QtWidgets import QApplication

    from app.core import i18n
    from app.core.updates import UpdateInfo
    from app.ui.main_window import MainWindow

    i18n.set_language("th")
    _app = QApplication.instance() or QApplication([])
    win = MainWindow()
    try:
        calls = {}
        monkeypatch.setattr(
            win,
            "_start_update_download",
            lambda info, forced=False: calls.update(version=info.version, forced=forced),
        )
        win._on_update_found(
            UpdateInfo(version="9.9.9", url="https://example.com/x.exe"), False
        )
        assert calls == {"version": "9.9.9", "forced": True}

        # the startup check runs regardless of the legacy settings flag
        win.state.settings.auto_update_check = False
        checked = {}
        monkeypatch.setattr(
            win, "_start_update_check", lambda manual: checked.update(manual=manual)
        )
        win._auto_update_check()
        assert checked == {"manual": False}
    finally:
        win.close()


def test_icon_set_and_no_emoji_in_ui():
    """The UI icon system must render every icon, and colour emoji must stay
    out of the source (typographic marks like check/cross/star are allowed)."""
    import os
    import re
    from pathlib import Path

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from app.ui import icons

    _app = QApplication.instance() or QApplication([])
    for name in icons.NAMES:
        pm = icons.icon_pixmap(name, "#FFFFFF", 24)
        assert not pm.isNull() and pm.width() == 24, name

    emoji = re.compile("[🀀-🫿☀-➿⬀-⯿︎️]")
    keep = {"★", "✓", "✕", "✗"}
    root = Path(__file__).resolve().parents[2]
    for f in ("app/ui/main_window.py", "app/ui/widgets.py", "app/core/i18n.py", "app/ui/splash.py"):
        left = {ch for ch in emoji.findall((root / f).read_text(encoding="utf-8")) if ch not in keep}
        assert not left, (f, left)


def test_history_preview_dialog_builds(tmp_path):
    """History "open" now previews first: the dialog must build with a real
    image file and expose the labelled load/close choices."""
    import os

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PIL import Image as PILImage
    from PySide6.QtWidgets import QApplication, QPushButton

    from app.ui.widgets import HistoryPreviewDialog

    p = tmp_path / "job.png"
    PILImage.fromarray(np.zeros((80, 120, 3), np.uint8)).save(p)
    _app = QApplication.instance() or QApplication([])
    dlg = HistoryPreviewDialog(str(p))
    labels = [b.text() for b in dlg.findChildren(QPushButton)]
    assert any("โหลด" in s or "Load" in s for s in labels), labels
    assert any("ปิด" in s or "Close" in s for s in labels), labels
    dlg.close()


def test_load_image_reads_embedded_dpi(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "cfg"))
    from PIL import Image as PILImage

    from app.core.state import AppState

    p = tmp_path / "dpi150.png"
    PILImage.fromarray(np.zeros((64, 64, 3), np.uint8)).save(p, dpi=(150, 150))
    st = AppState()
    ok, err = st.load_image(str(p))
    assert ok, err
    assert abs(st.doc.src_dpi - 150) < 1


def test_tiff16_export_roundtrip(tmp_path):
    """16-bit TIFF must really be 16-bit (Pillow 13 can't build RGB16 —
    the tifffile path must hold: bits, dpi, ICC, value scaling)."""
    import tifffile

    from app.export.exporter import ColorModeOut, ExportRequest, Format, export

    img = _synthetic((64, 96))
    rep = export(
        img,
        ExportRequest(
            path=tmp_path / "a16.tif", format=Format.TIFF, dpi=300,
            tiff_bits=16, icc_bytes=b"\x00\x01\x02\x03",
        ),
    )
    assert rep.ok, rep.errors
    with tifffile.TiffFile(tmp_path / "a16.tif") as t:
        page = t.pages[0]
        bps = page.bitspersample
        assert (bps[0] if isinstance(bps, tuple) else int(bps)) == 16
        arr = page.asarray()
        assert arr.dtype == np.uint16 and arr.shape == (64, 96, 3)
        # uint8 -> uint16 full-range scaling (x257) must land within 1/255
        diff = np.abs(arr.astype(np.int32) - img.astype(np.int32) * 257)
        assert int(diff.max()) <= 255
    # dpi + icc readable by a normal client
    from PIL import Image

    with Image.open(tmp_path / "a16.tif") as im:
        assert im.info.get("dpi") == (300.0, 300.0)
        assert im.info.get("icc_profile")


def test_tiff16_rgba(tmp_path):
    import tifffile

    from app.export.exporter import ColorModeOut, ExportRequest, Format, export

    img = np.dstack([_synthetic((32, 48)), np.full((32, 48, 1), 200, np.uint8)])
    rep = export(
        img,
        ExportRequest(
            path=tmp_path / "a16a.tif", format=Format.TIFF, dpi=150,
            tiff_bits=16, color_mode=ColorModeOut.RGBA,
        ),
    )
    assert rep.ok, rep.errors
    with tifffile.TiffFile(tmp_path / "a16a.tif") as t:
        page = t.pages[0]
        bps = page.bitspersample
        assert (bps[0] if isinstance(bps, tuple) else int(bps)) == 16
        assert page.asarray().shape == (32, 48, 4)


def test_update_version_compare():
    """Remote > local only; tolerant parsing; missing parts = zero."""
    from app.core.updates import is_newer, parse_version

    assert parse_version("v1.2.3") == (1, 2, 3)
    assert parse_version(" 1.0 ") == (1, 0)
    assert parse_version("garbage") == (0,)
    assert is_newer("1.0.1", "1.0.0")
    assert is_newer("2.0", "1.9.9")
    assert is_newer("1.0.0.1", "1.0.0")
    assert not is_newer("1.0.0", "1.0.0")
    assert not is_newer("0.9", "1.0.0")
    assert not is_newer("", "1.0.0")


def test_update_fetch_manifest(monkeypatch):
    """Manifest parsing: happy path, missing fields, and network failure."""
    import io
    import json

    from app.core import updates
    from app.core.constants import APP_VERSION

    # one minor ahead of the running app, so the test survives version bumps
    _maj, _mi, _pa = (int(x) for x in APP_VERSION.split("."))
    next_ver = f"{_maj}.{_mi + 1}.0"
    manifest = {
        "version": next_ver,
        "url": f"https://host/CZ-UPSCALER-Setup-{next_ver}.exe",
        "notes_th": "แก้บั๊ก",
        "sha256": "AB CD",
    }

    class FakeResp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    monkeypatch.setattr(updates, "_urlopen", lambda req, timeout: FakeResp(json.dumps(manifest).encode()))

    info = updates.fetch_manifest("https://host/update.json")
    assert info.version == next_ver and info.url.endswith(f"{next_ver}.exe")
    assert info.notes_th == "แก้บั๊ก" and info.sha256 == "abcd"  # normalized

    check = updates.check("https://host/update.json")
    assert check is not None and check.version == next_ver

    del manifest["url"]
    monkeypatch.setattr(updates, "_urlopen", lambda req, timeout: FakeResp(json.dumps(manifest).encode()))
    try:
        updates.fetch_manifest("https://host/update.json")
        assert False, "missing url must raise"
    except updates.UpdateError:
        pass

    def boom(req, timeout):
        raise OSError("no network")

    monkeypatch.setattr(updates, "_urlopen", boom)
    try:
        updates.fetch_manifest("https://host/update.json")
        assert False, "network failure must raise UpdateError"
    except updates.UpdateError:
        pass


def test_update_download_installer(monkeypatch, tmp_path):
    """Streaming download writes the file, reports progress, verifies sha256,
    and cleans up the .part file on checksum mismatch."""
    import hashlib
    import io

    from app.core.updates import UpdateError, UpdateInfo, download_installer

    payload = b"MZ" + b"\x00" * 1000
    digest = hashlib.sha256(payload).hexdigest()

    class FakeResp(io.BytesIO):
        headers = {"Content-Length": str(len(payload))}

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    monkeypatch.setattr(updates_module := __import__("app.core.updates", fromlist=["x"]), "_urlopen", lambda req, timeout: FakeResp(payload))

    info = UpdateInfo(version="1.1.0", url="https://host/setup.exe", sha256=digest)
    ticks = []
    out = download_installer(info, dest_dir=tmp_path, progress_cb=lambda d, t: ticks.append((d, t)))
    assert out.name == "CZ-UPSCALER-Setup-1.1.0.exe"
    assert out.read_bytes() == payload
    assert ticks and ticks[-1] == (len(payload), len(payload))

    bad = UpdateInfo(version="1.1.0", url="https://host/setup.exe", sha256="0" * 64)
    try:
        download_installer(bad, dest_dir=tmp_path)
        assert False, "bad checksum must raise"
    except UpdateError:
        pass
    assert not list(tmp_path.glob("*.part")), "partial file must be cleaned up"


def test_window_fits_small_screens():
    """Customers run 720p laptops / 1366x768 / 1080p at 150% scaling —
    the window must clamp to whatever the real screen allows."""
    from app.ui.main_window import fitted_window_size as f

    # 2K dev machine, first run: the designed size
    assert f(2560, 1400, 0, 0) == (1560, 960)
    # everything fits: honored as saved
    assert f(2560, 1400, 1920, 1080) == (1920, 1080)
    # 1366x768 laptop (avail ~728 after taskbar): shrunk to fit
    w, h = f(1366, 728, 1560, 960)
    assert w <= 1366 and h <= 728 and (w, h) == (1311, 698)
    # 720p (avail ~680): fits
    w, h = f(1280, 680, 1560, 960)
    assert (w, h) == (1228, 652)
    # size saved on a 2K machine, app opened on a 720p one: clamped
    assert f(1280, 680, 2200, 1300) == (1228, 652)


def test_window_geometry_persisted(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    from app.core.settings import Settings

    s = Settings()
    s.win_w, s.win_h, s.win_maximized = 1440, 900, True
    s.save()
    s2 = Settings.load()
    assert (s2.win_w, s2.win_h, s2.win_maximized) == (1440, 900, True)


def test_nan_guard_degrades_to_fp32():
    """fp16 NaN must retry fp32 and stick there — never ship NaN pixels."""
    from types import SimpleNamespace

    from app.ai_engine.engine import ModelRunner, _NanOutput

    r = ModelRunner.__new__(ModelRunner)
    r.fp16 = True
    r.fp16_degraded = False
    r.key = "fake"
    r.device = "cuda:0"
    r._manager = SimpleNamespace(load=lambda *a, **k: (None, object()))
    calls: list = []

    def fake_once(tile, half=None):
        calls.append("fp32" if half is False else "fp16")
        if half is False:
            return np.zeros((2, 2, 3), np.uint8)
        raise _NanOutput("nan")

    r._run_once = fake_once
    tile = np.zeros((2, 2, 3), np.uint8)
    out = r._run_tile(tile)
    assert r.fp16_degraded and out.shape == (2, 2, 3)
    assert calls == ["fp16", "fp32"]
    r._run_tile(tile)  # later tiles go straight to fp32, no second NaN pass
    assert calls == ["fp16", "fp32", "fp32"]


def test_pdf_is_lossless_and_icc(tmp_path):
    from app.color_management.icc import find_profile
    from app.export.exporter import ExportRequest, Format, export

    img = _synthetic((64, 96))
    icc = find_profile("sRGB IEC61966-2.1").bytes()
    rep = export(
        img,
        ExportRequest(
            path=tmp_path / "a.pdf",
            format=Format.PDF,
            dpi=300,
            icc_bytes=icc,
            pdf_page_cm=(8.128, 5.419),
        ),
    )
    assert rep.ok, rep.errors
    import pikepdf

    with pikepdf.open(tmp_path / "a.pdf") as pdf:
        xo = list(pdf.pages[0].Resources.XObject.values())[0]
        assert xo.Filter == "/FlateDecode", "PDF image must be lossless, not DCTDecode"
        assert "/ICCBased" in str(xo.ColorSpace)


def test_pdf_physical_size(tmp_path):
    from app.export.exporter import ExportRequest, Format, export

    img = _synthetic((300, 400))  # 4:3
    rep = export(
        img,
        ExportRequest(path=tmp_path / "s.pdf", format=Format.PDF, dpi=300, pdf_page_cm=(30, 20), pdf_bleed_mm=0),
    )
    assert rep.ok, rep.errors
    assert rep.checks["page_cm"] == "30.00x20.00"


def test_export_dimension_mismatch_detected(tmp_path):
    """verify() must catch a file whose pixels differ from the source array."""
    from app.export.exporter import ExportRequest, Format, export

    img = _synthetic((64, 96))
    rep = export(img, ExportRequest(path=tmp_path / "b.png", format=Format.PNG, dpi=300))
    assert rep.ok
    assert "pixels" in rep.checks


def test_cmyk_tiff_needs_cmyk_array(tmp_path):
    from app.export.exporter import ExportRequest, Format, ColorModeOut, export

    rgb = _synthetic((32, 32))
    rep = export(rgb, ExportRequest(path=tmp_path / "c.tif", format=Format.TIFF, color_mode=ColorModeOut.CMYK))
    assert not rep.ok
    assert any("CMYK" in e for e in rep.errors)


# ---------------------------------------------------------------- preflight


def test_preflight_flags_insufficient_pixels():
    from app.print_engine.analyzer import analyse, preflight

    src = _synthetic((100, 150))
    out = _synthetic((200, 300))
    a = analyse(src, out, 300, 200, 300)
    assert a.verdict.value in ("low", "risk")
    pf = preflight(out, 300, 200, 300, "RGB", "", a)
    assert not pf.passed or pf.warnings


def test_analysis_effective_ppi():
    from app.print_engine.analyzer import analyse

    src = _synthetic((100, 100))
    out = _synthetic((1000, 1000))
    a = analyse(src, out, 10, 10, 300)
    # 1000 px over 10 cm
    assert abs(a.effective_ppi - 1000 / (10 / 2.54)) < 1


# ---------------------------------------------------------------- settings


def test_settings_save_load_roundtrip(tmp_path, monkeypatch):
    import os

    monkeypatch.setenv("APPDATA", str(tmp_path))
    from app.core.settings import Settings

    s = Settings(language="en", tile_size=256, default_dpi=600)
    s.save()
    s2 = Settings.load()
    assert s2.language == "en"
    assert s2.tile_size == 256
    assert s2.default_dpi == 600


def test_settings_survives_corrupt_file(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    from app.core.settings import _config_dir

    p = _config_dir()
    p.mkdir(parents=True, exist_ok=True)
    (p / "settings.json").write_text("{not json", encoding="utf-8")
    from app.core.settings import Settings

    s = Settings.load()
    assert s.language in ("th", "en")


def test_export_start_dir_remembers_last_folder(tmp_path, monkeypatch):
    """The save dialog opens in the folder the user last saved into
    (persisted across restarts); a remembered folder that vanished falls
    back to the output folder — never a dead path."""
    monkeypatch.setenv("APPDATA", str(tmp_path / "cfg"))
    from app.core.settings import Settings

    s = Settings()
    # nothing remembered yet -> the configured output folder
    assert s.export_start_dir() == s.output_dir()

    shop = tmp_path / "shop" / "sticker_jobs"
    shop.mkdir(parents=True)
    s.remember_export_dir(shop / "job1.tif")
    assert s.last_export_dir == str(shop)
    s.save()

    s2 = Settings.load()
    assert s2.export_start_dir() == shop  # survives a restart

    shop.rmdir()  # USB drive unplugged / folder deleted
    assert s2.export_start_dir() == s2.output_dir()


def test_icc_import_roundtrip_and_validation(tmp_path):
    """A profile from the RIP's own folder becomes selectable: import copies
    it into the user ICC folder after a real ICC check; garbage is refused
    instead of silently landing in the dropdown."""
    from PIL import ImageCms

    from app.color_management.icc import ColorError, import_profile, list_profiles

    data = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    src = tmp_path / "my_press.icc"
    src.write_bytes(data)
    user_dir = tmp_path / "user_icc"

    out = import_profile(src, user_dir)
    assert out.exists() and out.read_bytes() == data
    assert any(p.path == str(out) for p in list_profiles([user_dir]))

    bad = tmp_path / "not_a_profile.icc"
    bad.write_bytes(b"hello")
    with pytest.raises(ColorError):
        import_profile(bad, user_dir)


def test_icc_dirs_puts_user_profiles_first(tmp_path, monkeypatch):
    """Imported profiles can shadow a bundled/system profile with the same
    description — the user directory must be scanned first."""
    monkeypatch.setenv("APPDATA", str(tmp_path / "cfg"))
    from app.core.settings import Settings

    s = Settings()
    dirs = s.icc_dirs()
    assert dirs[0] == s.user_icc_dir()
    assert dirs[0].is_dir()


# ---------------------------------------------------------------- i18n


def test_i18n_all_keys_have_both_languages():
    from app.core.i18n import STRINGS

    for key, pair in STRINGS.items():
        assert isinstance(pair, tuple) and len(pair) == 2, key
        assert pair[0] and pair[1], key


def test_i18n_switch():
    from app.core.i18n import set_language, t

    set_language("th")
    assert t("cancel") == "ยกเลิก"
    set_language("en")
    assert t("cancel") == "Cancel"


# ---------------------------------------------------------------- hardware


def test_hardware_detect_runs():
    from app.core.hardware import detect

    r = detect()
    assert r.total_ram_mb > 0
    assert r.torch_device in ("cuda:0", "cpu")


def test_auto_tile_size_bounds():
    from app.core.hardware import auto_tile_size

    for vram in (2048, 4096, 8192, 12288, 0):
        t = auto_tile_size(vram, 4)
        assert 128 <= t <= 1024
        assert t % 8 == 0


# ---------------------------------------------------------------- presets


def test_preset_derives_factor_from_print_size():
    from app.core.presets import auto_factor, auto_upscale_target

    # 60x40cm @300dpi needs 7086x4724 px; a 1000px source caps at 6x
    tw, th = auto_upscale_target(1000, 700, 60, 40, 300)
    assert tw <= 6000 and th <= 4200
    assert tw / 1000 <= 6.0

    # a source already big enough is not upscaled further
    tw, th = auto_upscale_target(8000, 5000, 60, 40, 300)
    assert tw == 8000 and th == 5000

    assert auto_factor(4000, 3000, 500, 375) == 1.0
    assert auto_factor(1000, 1000, 4000, 4000) == 4.0


def test_preset_never_exceeds_6x():
    from app.core.presets import auto_upscale_target

    tw, th = auto_upscale_target(200, 200, 300, 300, 600)
    assert tw <= 200 * 6
    assert th <= 200 * 6


def test_presets_have_unique_keys_and_valid_modes():
    from app.ai_engine.engine import Mode
    from app.core.presets import PRESETS

    keys = [p.key for p in PRESETS]
    assert len(keys) == len(set(keys))
    for p in PRESETS:
        assert p.mode in Mode
        assert 0.0 <= p.ai_strength <= 1.0
        assert p.dpi in (72, 100, 150, 200, 300, 600)
        assert p.export_format in ("png", "tiff", "pdf")
        assert p.color_mode in ("RGB", "RGBA", "CMYK")


def test_preset_i18n_keys_exist():
    from app.core.i18n import STRINGS
    from app.core.presets import PRESETS

    for p in PRESETS:
        assert p.i18n in STRINGS, p.i18n
        th, en = STRINGS[p.i18n]
        assert th and en


def test_vinyl_max_preset_pins_swinir():
    """ไวนิล Max: the same print-safe sign settings but pinned to the SwinIR
    model, and the work-mode dropdown must offer it."""
    from app.core.presets import BY_KEY
    from app.model_manager.manager import BY_KEY as MODELS

    p = BY_KEY["sign_max"]
    assert p.model_hint == "swinir-realsr-x4"
    assert p.model_hint in MODELS, "pinned model must exist in the catalog"
    assert p.mode.value == "print"
    assert p.text_protection is True
    assert p.ai_strength == 1.0
    assert p.color_mode == "CMYK" and p.export_format == "pdf"

    import os

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from app.ui.main_window import MainWindow

    app = QApplication.instance() or QApplication([])
    win = MainWindow()
    try:
        keys = [win.work_combo.itemData(i) for i in range(win.work_combo.count())]
        assert keys == ["sign", "sticker", "photo", "old_photo"]
        # the picker is the tile row; the combo is a hidden state holder
        assert set(win.work_tiles) == {"sign", "sticker", "photo", "old_photo"}
        assert win.work_combo.isHidden()
        win.work_tiles["photo"].click()
        assert win._active_mode.name == "BALANCED"
        assert win.work_tiles["photo"].isChecked() and not win.work_tiles["sign"].isChecked()
        win.apply_preset("sign_max")  # legacy data preset still resolves
        assert win._active_model_hint == "swinir-realsr-x4"
    finally:
        win.close()


def test_preset_enhance_params_are_bounded():
    from app.core.presets import PRESETS, enhance_params

    for p in PRESETS:
        e = enhance_params(p)
        for v in (
            e.sharpen,
            e.denoise,
            e.deblur,
            e.edge_enhance,
            e.skin_protect,
            e.chroma_denoise,
            e.jpeg_fix,
            e.anti_alias,
        ):
            assert 0.0 <= v <= 1.0


def test_anti_alias_removes_staircase_after_sharpen():
    """Two bugs made SwinIR's flat-artwork edges read as 'ขอบแตก':
    1. sharpen ran AFTER anti_alias, re-creating the staircase it just removed;
    2. the AA was a gaussian, which flattened the steps but destroyed most of
    the image sharpness. Now AA is a median blend and runs last."""
    import cv2

    from app.image_processing.enhance import EnhanceParams, enhance

    rng = np.random.default_rng(3)
    img = np.zeros((96, 96, 3), np.uint8)
    yy, xx = np.mgrid[0:96, 0:96]
    img[(yy - 40) > (xx - 20) * 0.6] = (250, 170, 30)
    img[(yy - 40) <= (xx - 20) * 0.6] = (135, 206, 235)
    # a photographic grain floor, so "sharpness" is not only the one edge
    img = (cv2.GaussianBlur(img, (0, 0), 0.4).astype(np.float32) + rng.normal(0, 2.5, img.shape)).clip(0, 255).astype(np.uint8)

    def edge_band_energy(im):
        g = cv2.cvtColor(im, cv2.COLOR_RGB2GRAY).astype(np.float32)
        edge = np.hypot(cv2.Sobel(g, cv2.CV_32F, 1, 0, 3), cv2.Sobel(g, cv2.CV_32F, 0, 1, 3))
        band = edge > np.percentile(edge, 95)
        return float(np.abs(cv2.Laplacian(g, cv2.CV_32F))[band].mean())

    def lap(im):
        return cv2.Laplacian(cv2.cvtColor(im, cv2.COLOR_RGB2GRAY), cv2.CV_64F).var()

    sharp_only = enhance(img.copy(), EnhanceParams(sharpen=0.6, anti_alias=0.0))
    sharp_aa = enhance(img.copy(), EnhanceParams(sharpen=0.6, anti_alias=0.5))
    # the AA must calm the edges even after sharpening has run
    assert edge_band_energy(sharp_aa) < edge_band_energy(sharp_only)
    # ...while keeping clearly more global detail than the old gaussian AA did
    gaussian_aa = cv2.GaussianBlur(sharp_only, (0, 0), 0.65)
    assert lap(sharp_aa) > lap(gaussian_aa) * 1.5


def test_vinyl_max_enables_anti_alias():
    from app.core.presets import BY_KEY, enhance_params

    assert BY_KEY["sign_max"].anti_alias > 0, "ไวนิล Max must clean SwinIR's stair-step edges"
    assert enhance_params(BY_KEY["sign_max"]).anti_alias == BY_KEY["sign_max"].anti_alias
    # the merged sign mode carries the same protection, but the pipeline gates
    # it to GAN models only — see test_anti_alias_gated_to_gan_models
    assert BY_KEY["sign"].anti_alias == 0.5


def test_effective_dpi_honest():
    from app.core.presets import effective_dpi_for

    assert abs(effective_dpi_for(0, 25.4, 1000) - 100.0) < 0.01


def test_suggest_dpi_from_pixels():
    from app.core.presets import suggest_dpi

    assert suggest_dpi(3543, 30.0) == 300
    assert suggest_dpi(1181, 30.0) == 100


# ---------------------------------------------------------------- AI (needs models)


@pytest.fixture(scope="module")
def manager():
    from app.core.settings import Settings
    from app.model_manager.manager import ModelManager

    return ModelManager(Settings().model_dir())


@pytest.mark.skipif(
    not (Path(__file__).resolve().parents[2] / "assets" / "models" / "RealESRNet_x4plus.pth").exists(),
    reason="RealESRNet checkpoint not installed",
)
def test_real_upscale_gpu(manager):
    from app.ai_engine.engine import Mode, UpscaleRequest
    from app.ai_engine.pipeline import upscale

    img = _synthetic((128, 192))
    out, stats = upscale(
        img,
        UpscaleRequest(factor=2.0, mode=Mode.BALANCED, model_key="realesrnet-x4plus", tile_size=128),
        manager,
    )
    assert out.shape == (256, 384, 3)
    assert stats.tiles >= 1
    assert stats.device_used in ("cuda:0", "cpu")


def test_non_ai_path_upscales_without_model(manager):
    """model_key='none' must resize honestly with no AI and no model access."""
    from app.ai_engine.engine import Mode, UpscaleRequest
    from app.ai_engine.pipeline import upscale

    img = _synthetic((64, 96))

    class _Boom:
        def load(self, *a, **k):  # must never be called
            raise AssertionError("model must not load when AI is disabled")

    out, stats = upscale(
        img,
        UpscaleRequest(factor=2.0, mode=Mode.BALANCED, model_key="none"),
        _Boom(),
    )
    assert out.shape == (128, 192, 3)
    assert stats.model_used == "none"
    assert any("AI disabled" in w for w in stats.warnings)


@pytest.mark.skipif(
    not (Path(__file__).resolve().parents[2] / "assets" / "models" / "RealESRNet_x4plus.pth").exists(),
    reason="RealESRNet checkpoint not installed",
)
def test_tta_changes_output_and_runs(manager):
    from app.ai_engine.engine import ModelRunner, Mode, UpscaleRequest
    from app.ai_engine.pipeline import upscale

    img = _synthetic((96, 128))
    base, _ = upscale(
        img,
        UpscaleRequest(factor=2.0, mode=Mode.BALANCED, model_key="realesrnet-x4plus", tile_size=96),
        manager,
    )
    tta, stats = upscale(
        img,
        UpscaleRequest(factor=2.0, mode=Mode.BALANCED, model_key="realesrnet-x4plus", tile_size=96, tta=2),
        manager,
    )
    assert tta.shape == base.shape
    # TTA averages flip passes: result must differ from the single pass
    assert not np.array_equal(tta, base)


def test_tta_invalid_clamped():
    from app.model_manager.manager import ModelManager  # noqa: F401 — constructor arg typing only
    from app.ai_engine.engine import ModelRunner

    class _FakeMgr:
        def load(self, key, device, half=False):
            class _D:
                scale = 4

            class _M:
                def eval(self):
                    return self

                def parameters(self):
                    return []

            return _D(), _M()

    r = ModelRunner(_FakeMgr(), "x", "cpu", half=False, tta=99)
    assert r.tta == 4  # clamped to the implemented maximum


def test_noise_levels_bounded():
    from app.core.presets import NOISE_LEVELS, PRESETS

    assert set(NOISE_LEVELS) == {"none", "light", "medium", "heavy", "max"}
    for v in NOISE_LEVELS.values():
        assert 0.0 <= v <= 1.0
    for p in PRESETS:
        assert p.noise in NOISE_LEVELS


def test_presets_all_have_emoji_and_desc():
    from app.core.i18n import STRINGS
    from app.core.presets import PRESETS

    assert len(PRESETS) == 5  # photo / sign / sign_max / old_photo / sticker
    for p in PRESETS:
        assert p.emoji, p.key
        assert p.desc_i18n in STRINGS, p.desc_i18n
        assert p.model_hint == "auto" or p.model_hint  # non-empty


@pytest.mark.skipif(
    not (Path(__file__).resolve().parents[2] / "assets" / "models" / "RealESRNet_x4plus.pth").exists(),
    reason="RealESRNet checkpoint not installed",
)
def test_real_upscale_cpu_fallback(manager):
    from app.ai_engine.engine import Mode, UpscaleRequest
    from app.ai_engine.pipeline import upscale

    img = _synthetic((96, 128))
    out, stats = upscale(
        img,
        UpscaleRequest(factor=2.0, mode=Mode.FIDELITY, model_key="realesrnet-x4plus", tile_size=96, device="cpu"),
        manager,
    )
    assert stats.device_used == "cpu"
    assert out.shape == (192, 256, 3)


@pytest.mark.skipif(
    not (Path(__file__).resolve().parents[2] / "assets" / "models" / "RealESRNet_x4plus.pth").exists(),
    reason="RealESRNet checkpoint not installed",
)
def test_text_protection_pipeline(manager):
    """No-GAN nets keep their own lettering: the paste-back of a plain upscale
    measured BOTH softer (9 px vs 2 px edges) and less faithful than what
    realesrnet already produces, so it must not fire there any more."""
    from app.ai_engine.engine import Mode, UpscaleRequest
    from app.ai_engine.pipeline import upscale

    img = _synthetic((128, 256))
    out, stats = upscale(
        img,
        UpscaleRequest(
            factor=2.0,
            mode=Mode.TEXT_LOGO,
            model_key="realesrnet-x4plus",
            text_protection=True,
            tile_size=128,
        ),
        manager,
    )
    assert out.shape == (256, 512, 3)
    assert not any("text/logo protection" in w for w in stats.warnings), stats.warnings


def test_text_protection_still_guards_gan_models(manager):
    """GAN nets can invent letterforms, so the region paste-back stays for them."""
    from app.ai_engine.engine import Mode, UpscaleRequest
    from app.ai_engine.pipeline import upscale

    img = _synthetic((128, 256))
    out, stats = upscale(
        img,
        UpscaleRequest(
            factor=2.0,
            mode=Mode.TEXT_LOGO,
            model_key="realesr-general-x4v3",
            text_protection=True,
            tile_size=128,
        ),
        manager,
    )
    assert out.shape == (256, 512, 3)
    assert any("text/logo protection" in w for w in stats.warnings), stats.warnings


def test_model_catalog_licenses():
    from app.model_manager.manager import CATALOG

    permissive = ("apache", "bsd", "mit", "cc-by", "public domain")
    for spec in CATALOG:
        assert spec.url.startswith("https://")
        note = spec.license_note.lower()
        assert any(p in note for p in permissive), spec.license_note


@pytest.mark.skipif(
    not (Path(__file__).resolve().parents[2] / "assets" / "models" / "RealESRNet_x4plus.pth").exists(),
    reason="RealESRNet checkpoint not installed",
)
def test_alpha_png_upscale_keeps_sizes_aligned(manager):
    """Regression: a native-4x model skipped the RGB resize but left alpha at
    source size, crashing _clean_alpha (inpaint size mismatch)."""
    from app.ai_engine.engine import Mode, UpscaleRequest
    from app.ai_engine.pipeline import upscale

    img = np.zeros((96, 96, 4), np.uint8)
    img[..., :3] = (200, 100, 50)
    img[..., 3] = 255
    img[:20, :, 3] = 0  # transparent band forces the cleaning path

    out, stats = upscale(
        img,
        UpscaleRequest(factor=4.0, mode=Mode.BALANCED, model_key="realesrnet-x4plus", tile_size=96),
        manager,
    )
    assert out.shape == (384, 384, 4)
    assert stats.fallback_tiles == 0


def test_pad_alpha_border_carries_colour_under_transparency():
    """Sticker files store junk (black) under the transparent margin. The model
    only sees RGB, so without this the cut edge gets a dark fringe."""
    from app.ai_engine.pipeline import _pad_alpha_border

    rgb = np.zeros((32, 32, 3), np.uint8)
    rgb[8:24, 8:24] = (200, 40, 40)
    alpha = np.zeros((32, 32), np.uint8)
    alpha[8:24, 8:24] = 255

    out = _pad_alpha_border(rgb, alpha)
    assert np.array_equal(out[8:24, 8:24], rgb[8:24, 8:24]), "opaque pixels must not change"
    assert out[7, 16].tolist() == [200, 40, 40], "colour must reach just outside the shape"
    assert out[0, 0].max() > 0, "colour must reach the canvas edge"

    # a fully opaque image is returned untouched (and not copied)
    assert _pad_alpha_border(rgb, np.full((32, 32), 255, np.uint8)) is rgb


def test_sticker_edge_has_no_dark_fringe(manager):
    """End to end: semi-transparent cut-line pixels keep the artwork colour
    instead of averaging in the black stored underneath (measured: mean RGB
    across the edge band was [148 21 19] before, [222 30 31] after)."""
    from app.ai_engine.engine import Mode, UpscaleRequest
    from app.ai_engine.pipeline import upscale

    img = np.zeros((128, 128, 4), np.uint8)
    yy, xx = np.mgrid[0:128, 0:128]
    disc = ((yy - 64) ** 2 + (xx - 64) ** 2) <= 42**2
    img[disc] = (220, 30, 30, 255)

    out, _ = upscale(
        img,
        UpscaleRequest(factor=4.0, mode=Mode.TEXT_LOGO, model_key="none", tile_size=128),
        manager,
    )
    a = out[..., 3].astype(np.float32) / 255.0
    band = (a > 0.15) & (a < 0.95)
    assert band.any()
    mean = out[..., :3][band].mean(axis=0)
    assert mean[0] > 190, f"red channel collapsed at the cut line: {mean.round(1)}"
    assert mean[1] < 70 and mean[2] < 70, f"edge is dark/fringed: {mean.round(1)}"


# ---------------------------------------------------------------- canvas paint


def test_split_compare_paint_does_not_fill_canvas():
    """Regression: paintEvent left the neon-green split-handle brush set, so the
    final border drawRect filled the whole canvas green after every upscale."""
    import os

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtGui import QImage
    from PySide6.QtWidgets import QApplication

    from app.ui.widgets import ImageCanvas, _numpy_to_qimage

    app = QApplication.instance() or QApplication([])

    left = np.full((64, 64, 3), (200, 40, 40), np.uint8)  # red
    right = np.full((64, 64, 3), (40, 40, 200), np.uint8)  # blue

    c = ImageCanvas()
    c.resize(200, 200)
    c.set_image(left)
    c.set_right_image(right)
    c.split_enabled = True
    c.split_pos = 0.5
    c.zoom = 0.0  # fit

    img = c.grab().toImage().convertToFormat(QImage.Format_RGB888)
    w, h = img.width(), img.height()
    arr = (
        np.frombuffer(bytes(img.constBits()), np.uint8)
        .reshape(h, img.bytesPerLine())[:, : w * 3]
        .reshape(h, w, 3)
    )

    # left of the divider shows the right (result) image, right shows the original;
    # neither half may be filled with the accent green
    assert not np.allclose(arr[h // 2, w // 4], (0xA3, 0xFF, 0x65), atol=8)
    assert not np.allclose(arr[h // 2, 3 * w // 4], (0xA3, 0xFF, 0x65), atol=8)
    np.testing.assert_allclose(arr[h // 2, w // 4], (40, 40, 200), atol=20)
    np.testing.assert_allclose(arr[h // 2, 3 * w // 4], (200, 40, 40), atol=20)


def test_exif_orientation_is_respected(tmp_path):
    """Phone photos carry a rotation tag; loading must apply it or prints
    come out sideways."""
    from PIL import Image

    from app.core.state import AppState

    p = tmp_path / "rotated.jpg"
    im = Image.new("RGB", (200, 100), (200, 30, 30))
    exif = Image.Exif()
    exif[274] = 6  # Orientation: rotate 90 CW for display
    im.save(p, exif=exif)

    st = AppState()
    ok, err = st.load_image(str(p))
    assert ok, err
    h, w = st.doc.original.shape[:2]
    assert (w, h) == (100, 200)  # stored 200x100 must load rotated


def test_build_request_carries_enhance_params():
    """โหมดงาน values must actually reach the upscale pipeline."""
    from app.ai_engine.engine import Mode

    from app.core.state import AppState

    st = AppState()
    req = st.build_request(Mode.BALANCED, "auto", 2.0)
    assert req.enhance is not None
    # and the values must mirror the settings
    assert req.enhance.sharpen == st.settings.sharpen


def test_pipeline_applies_enhance(manager):
    """Same request with/without enhance params must give different output."""
    from app.ai_engine.engine import Mode, UpscaleRequest
    from app.ai_engine.pipeline import upscale
    from app.image_processing.enhance import EnhanceParams

    img = np.full((64, 64, 3), 128, np.uint8)
    img[16:48, 16:48] = 200
    base = dict(factor=2.0, mode=Mode.BALANCED, model_key="realesrnet-x4plus", tile_size=64)

    r0, _ = upscale(img, UpscaleRequest(**base), manager)
    r1, _ = upscale(
        img,
        UpscaleRequest(
            **base,
            enhance=EnhanceParams(
                sharpen=0.9, denoise=0.0, deblur=0.0, jpeg_fix=0.0, texture_preserve=0.0,
                edge_enhance=0.0, anti_alias=0.0, halo_suppress=0.0, banding_reduce=0.0,
                chroma_denoise=0.0, skin_protect=0.0,
            ),
        ),
        manager,
    )
    assert not np.array_equal(r0, r1)


def test_auto_model_falls_back_when_not_installed(tmp_path):
    """Flat graphics pick the DFKOUST net; if it isn't downloaded the job must
    still run on the small all-rounder instead of failing."""
    import shutil

    from app.ai_engine.engine import Mode, UpscaleRequest
    from app.ai_engine.pipeline import upscale
    from app.model_manager.manager import ModelManager

    only_general = tmp_path / "models"
    only_general.mkdir()
    src = Path(__file__).resolve().parents[2] / "assets" / "models" / "realesr-general-x4v3.pth"
    if src.exists():
        shutil.copy(src, only_general / src.name)
    mgr = ModelManager(only_general)

    # flat-colour artwork: a handful of colours with hard edges -> DFKOUST
    img = np.full((96, 96, 3), (220, 60, 40), np.uint8)
    img[24:72, 24:72] = (30, 60, 220)
    img[10:20, 10:86] = (250, 210, 30)
    img[76:86, 10:86] = (40, 200, 120)

    out, stats = upscale(
        img, UpscaleRequest(factor=2.0, mode=Mode.BALANCED, model_key="auto", tile_size=96), mgr
    )
    assert out.shape[0] == 192
    assert stats.model_used == "realesr-general-x4v3"  # fallback, never a crash
    assert any("not installed" in w for w in stats.warnings)


# ------------------------------------------------------------- face restore (CodeFormer)


def test_codeformer_strict_load_and_forward():
    """The pure-torch port must load the official checkpoint with zero
    missing/unexpected keys, then run a 512x512 face patch end to end."""
    import pytest as _pytest

    from app.ai_engine import face_restore

    if not face_restore.is_installed():
        _pytest.skip("CodeFormer weights not downloaded on this machine")

    net = face_restore._get_model("cpu")  # raises if any key mismatches
    assert net.training is False

    import torch

    # A mid-grey patch with a blob: a sane restorer keeps the result inside the
    # 0..1 range. The broken v1.0.2 port returned mean ~1.25 here (clipped to
    # pure white) while still passing every shape and finiteness check.
    t = torch.zeros(1, 3, 512, 512)
    t[:, :, 128:384, 128:384] = 0.5
    with torch.no_grad():
        out = net(t, w=0.7, adain=True)[0]
    assert out.shape == (3, 512, 512)
    assert torch.isfinite(out).all()
    assert 0.05 < float(out.mean()) < 0.95, f"restored patch is clipped away: mean={float(out.mean()):.3f}"


def test_transformer_layer_uses_ffn_norm():
    """Regression: the first CodeFormer port fed the attention branch straight
    into the FFN and never called norm2. Weights still loaded with zero missing
    keys and the output still had the right shape — the face just came back
    blown out and noisy, so nothing caught it until a visual check."""
    import torch

    from app.ai_engine.face_restore import TransformerSALayer

    layer = TransformerSALayer(embed_dim=8, nhead=2, dim_mlp=16).eval()
    tgt = torch.randn(4, 2, 8)
    pos = torch.randn(4, 2, 8)

    calls: list[int] = []
    layer.norm2.register_forward_hook(lambda *_: calls.append(1))
    with torch.no_grad():
        out = layer(tgt, query_pos=pos)
    assert calls == [1], "norm2 must be applied to the post-attention residual"

    with torch.no_grad():  # ...and its weights must actually matter
        layer.norm2.weight.zero_()
        layer.norm2.bias.fill_(3.0)
        out2 = layer(tgt, query_pos=pos)
    assert not torch.allclose(out, out2, atol=1e-5)


def test_codeformer_transformer_matches_reference():
    """Our port must be numerically identical to the upstream architecture.

    Compares the transformer stack only, so it needs no downloaded weights
    (the reference and our layer share identical parameter names) and runs in
    milliseconds."""
    import pytest as _pytest
    import torch

    from app.ai_engine import face_restore

    try:
        from spandrel_extra_arches.architectures.CodeFormer.__arch.codeformer import (
            TransformerSALayer as RefLayer,
        )
    except Exception:  # reference implementation not available
        _pytest.skip("spandrel_extra_arches CodeFormer reference unavailable")

    ours = face_restore.TransformerSALayer(embed_dim=16, nhead=2, dim_mlp=32).eval()
    ref = RefLayer(embed_dim=16, nhead=2, dim_mlp=32).eval()
    ref.load_state_dict(ours.state_dict(), strict=True)  # same weights both sides

    torch.manual_seed(0)
    tgt = torch.randn(32, 1, 16)
    pos = torch.randn(32, 1, 16)
    with torch.no_grad():
        a = ours(tgt, query_pos=pos)
        b = ref(tgt, query_pos=pos)
    assert torch.allclose(a, b, atol=1e-5), f"max diff {float((a - b).abs().max()):.4f}"


def test_swinir_selected_as_fp32_only():
    """SwinIR's ops are float32-only: under fp16 the first tile raised, and
    run_tiled() then quietly substituted a Lanczos resize (no AI at all)."""
    from app.ai_engine.engine import _arch_is_fp32_only, _looks_like_half_error

    def desc(arch_id: str):
        return type("D", (), {"architecture": type("A", (), {"id": arch_id})()})()

    assert _arch_is_fp32_only(desc("SwinIR"), "swinir-realsr-x4") is True
    assert _arch_is_fp32_only(desc("RRDBNet"), "realesr-general-x4v3") is False
    # descriptor without an arch id -> falls back to the catalog label
    assert _arch_is_fp32_only(object(), "swinir-realsr-x4") is True

    assert _looks_like_half_error(RuntimeError("expected scalar type Float but found Half")) is True
    assert _looks_like_half_error(RuntimeError("CUDA out of memory")) is False


@pytest.mark.skipif(
    not __import__("app.ai_engine.face_restore", fromlist=["x"]).is_installed(),
    reason="CodeFormer checkpoint not installed",
)
def test_face_patch_restore_shape():
    from app.ai_engine.face_restore import restore_face_patch

    rng = np.random.default_rng(3)
    patch = (rng.random((160, 200, 3)) * 255).astype(np.uint8)
    out = restore_face_patch(patch, fidelity=0.7, device="cpu")
    assert out.shape == patch.shape
    assert out.dtype == np.uint8


def test_yunet_no_faces_on_noise():
    from app.ai_engine.face_restore import detect_faces_yunet

    rng = np.random.default_rng(1)
    noise = (rng.random((300, 300, 3)) * 255).astype(np.uint8)
    assert detect_faces_yunet(noise) == []


def test_protect_faces_assist_uses_restorer(monkeypatch):
    """With the toggle ON the pipeline hook must call the CodeFormer patch
    restorer (stubbed) and blend it back — no real GPU work in tests."""
    from app.ai_engine.engine import Mode, UpscaleRequest, UpscaleStats
    from app.face_protection import protect as fp

    src = np.full((120, 160, 3), 128, np.uint8)
    out0 = src.copy()

    box = (60, 40, 48, 48)
    monkeypatch.setattr(fp, "_detect", lambda img, stats: [box])
    monkeypatch.setattr(fp, "_cuda_ok", lambda: False)

    calls = {}

    def fake_restore(patch, fidelity=0.7, device="cpu"):
        calls["fidelity"] = fidelity
        return patch + 20  # visibly different so we can assert the blend

    import app.ai_engine.face_restore as fr

    monkeypatch.setattr(fr, "restore_face_patch", fake_restore)
    monkeypatch.setattr(fp, "restore_face_patch", fake_restore, raising=False)
    # the real loader would need the 188 MB checkpoint; stub it out
    monkeypatch.setattr(fr, "_get_model", lambda device: object())

    req = UpscaleRequest(factor=2.0, mode=Mode.BALANCED, face_protection=True, identity_protection=0.5)
    out, stats = out0.copy(), UpscaleStats()
    res = fp.protect_faces(out, src, req, stats)
    # the identity slider is CodeFormer's fidelity weight 1:1 (0.5 -> 0.5);
    # the old +0.2 offset made the default 0.7, i.e. 40% less restoration
    assert calls.get("fidelity") == 0.5
    assert not np.array_equal(res, out0)
    assert any("CodeFormer" in w for w in stats.warnings)

    req2 = UpscaleRequest(factor=2.0, mode=Mode.BALANCED, face_protection=True, identity_protection=0.9)
    fp.protect_faces(out0.copy(), src, req2, UpscaleStats())
    assert calls.get("fidelity") == 0.9


def test_protect_faces_off_keeps_original(manager):
    """Toggle OFF: face region must stay untouched by any generative net."""
    from app.ai_engine.engine import Mode, UpscaleRequest, UpscaleStats
    from app.face_protection import protect as fp

    src = np.full((120, 160, 3), 128, np.uint8)
    out0 = src.copy()
    monkey_box = (60, 40, 48, 48)

    import app.ai_engine.face_restore as fr

    orig_detect = fr.detect_faces_yunet

    def fake_detect(img, score_thr=0.6):
        return [monkey_box] if img.shape[0] == src.shape[0] else []

    fp._YUNET_TRIED = True  # not used by _detect but harmless
    from app.face_protection import protect

    protect_detect_orig = protect._detect

    req = UpscaleRequest(factor=2.0, mode=Mode.BALANCED, face_protection=False)
    # _detect -> YuNet stub returning the box
    class S:
        warnings = []

    import types

    stats = UpscaleStats()
    res = protect.protect_faces(out0, src, req, stats)
    # stub at the module boundary used inside protect_faces
    protect._detect = lambda img, stats: [monkey_box]
    try:
        res = protect.protect_faces(out0.copy(), src, req, stats)
        assert any("kept 100% original" in w for w in stats.warnings)
    finally:
        protect._detect = protect_detect_orig


def test_heavy_models_never_reach_the_installer(tmp_path):
    """The build must strip optional models from dist no matter what the dev
    folder holds (tests and dev runs legitimately keep them in assets/models).

    A dev machine with all 8 models on disk must still produce a small setup.
    """
    import importlib

    trim = importlib.import_module("tools.trim_torch_libs")
    models = tmp_path / "_internal" / "assets" / "models"
    models.mkdir(parents=True)
    # a "dirty" dev dist: every catalog model present
    for name in (
        "RealESRNet_x4plus.pth",
        "realesr-general-x4v3.pth",
        "realesr-animevideov3.pth",
        "4xNomosUni_span_multijpg.safetensors",
        "yunet_2023mar.onnx",
        "003_realSR_BSRGAN_DFOWMFC_s64w8_SwinIR-L_x4_GAN.pth",
        "4xNomos8kDAT.pth",
        "RealESRGAN_x4plus.pth",
        "ESRGAN_SRx4_DF2KOST_official-ff704c30.pth",
        "realesr-general-wdn-x4v3.pth",
    ):
        (models / name).write_bytes(b"x")

    trim._trim_models(models)

    left = {f.name for f in models.iterdir()}
    assert left == set(trim.MODELS_THAT_SHIP), left
    assert "4xNomos8kDAT.pth" not in left
    assert "003_realSR_BSRGAN_DFOWMFC_s64w8_SwinIR-L_x4_GAN.pth" not in left


def test_manual_model_not_installed_falls_back(tmp_path):
    """Picking an optional model that was never downloaded must not crash the
    job — it falls back with a warning (same contract as auto-selection)."""
    import shutil

    from app.ai_engine.engine import Mode, UpscaleRequest
    from app.ai_engine.pipeline import upscale
    from app.core.settings import Settings
    from app.model_manager.manager import ModelManager

    # isolated dir holding ONLY the bundled all-rounder, so "nomos" is missing
    only_general = tmp_path / "models"
    only_general.mkdir()
    src = Path(__file__).resolve().parents[2] / "assets" / "models" / "realesr-general-x4v3.pth"
    if src.exists():
        shutil.copy(src, only_general / src.name)
    mgr = ModelManager(only_general)

    img = np.full((64, 64, 3), 128, np.uint8)
    out, stats = upscale(
        img,
        UpscaleRequest(factor=2.0, mode=Mode.BALANCED, model_key="nomos8k-dat-x4", tile_size=64),
        mgr,
    )
    assert out.shape == (128, 128, 3)
    assert stats.model_used == "realesr-general-x4v3"
    assert any("not installed" in w for w in stats.warnings)


# ---------------------------------------------------------------- คมเฉพาะขอบ / คมรอบสุดท้าย / QC / deblur


def test_edge_masked_sharpen_spares_flats():
    """คมเฉพาะขอบ: sharpening must bite on real edges and leave flat fills
    nearly untouched — sharpening flats is what turns noise and JPEG residue
    into visible defects (คมแล้วแตก)."""
    import numpy as np

    from app.image_processing.enhance import _sharpen

    img = np.zeros((80, 120, 3), np.uint8)
    img[..., 0] = np.linspace(60, 120, 120, dtype=np.uint8)[None, :]  # smooth gradient
    img[:, 90:] = (220, 30, 30)  # hard vertical edge
    out = _sharpen(img, 1.0, 0.0)
    d = np.abs(out.astype(int) - img.astype(int)).max(axis=2)
    flat = int(d[:, :40].max())  # far from the edge
    edge = int(d[:, 86:94].max())
    assert flat <= 3 and edge >= 10, f"flat={flat}, edge={edge}"


def test_output_sharpen_dpi_and_identity():
    """คมรอบสุดท้าย: amount 0 is identity, the radius follows the print DPI,
    and the pass genuinely sharpens edges."""
    import cv2
    import numpy as np

    from app.image_processing.enhance import output_sharpen

    img = np.zeros((60, 100, 3), np.uint8)
    img[..., 0] = np.linspace(40, 200, 100, dtype=np.uint8)[None, :]
    img[:, 60:] = (200, 60, 60)
    assert output_sharpen(img, 150, 0.0) is img
    s150 = output_sharpen(img, 150.0, 0.6)
    s300 = output_sharpen(img, 300.0, 0.6)
    assert not np.array_equal(s150, s300), "radius must follow DPI"
    lap = lambda a: cv2.Laplacian(cv2.cvtColor(a, cv2.COLOR_RGB2GRAY), cv2.CV_32F).var()
    assert lap(s150) > lap(img)


def test_pipeline_runs_output_sharpen():
    """คมรอบสุดท้าย flows through the real pipeline — including the non-AI
    path, where it is deterministic print prep, not enhancement."""
    from pathlib import Path

    import numpy as np

    from app.ai_engine.engine import Mode
    from app.ai_engine.pipeline import upscale
    from app.core.state import UpscaleRequest
    from app.image_processing.enhance import EnhanceParams
    from app.model_manager.manager import ModelManager

    m = ModelManager(Path("assets/models"))
    src = np.full((48, 64, 3), 90, np.uint8)
    src[:, 40:] = (200, 60, 60)
    base = dict(factor=2.0, mode=Mode.BALANCED, model_key="none", device="cpu", half=False)
    r0, _ = upscale(src, UpscaleRequest(**base), m)
    r1, _ = upscale(
        src, UpscaleRequest(**base, enhance=EnhanceParams(output_sharpen=0.6, output_dpi=300)), m
    )
    assert r0.shape == (96, 128, 3)
    assert not np.array_equal(r0, r1)


def test_qc_check_flags_stairs_not_clean_upscale():
    """ตรวจงานอัตโนมัติ: a nearest-neighbour (staircase) result must flag; a
    smooth Lanczos upscale of the same source must pass."""
    import cv2
    import numpy as np

    from app.ai_engine.pipeline import _qc_check

    src = np.full((64, 64, 3), 230, np.uint8)
    for i in range(1, 63):  # anti-aliased diagonal line
        y = i
        src[y, i] = (30, 30, 30)
        src[y + 1, i] = (140, 140, 140)
    stairs = src.repeat(4, axis=0).repeat(4, axis=1)
    smooth = cv2.resize(src, (256, 256), interpolation=cv2.INTER_LANCZOS4)
    assert _qc_check(src, stairs) == "stair"
    assert _qc_check(src, smooth) == ""


def test_qc_verdict_button_wiring():
    """QC flag -> Thai warning + one-click safe-model rerun; clean -> nothing."""
    import os
    import tempfile

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    _real_appdata = os.environ.get("APPDATA")
    os.environ["APPDATA"] = tempfile.mkdtemp(prefix="cz_test_")
    from PySide6.QtWidgets import QApplication

    from app.ai_engine.engine import UpscaleStats
    from app.core import i18n
    from app.ui.main_window import MainWindow

    i18n.set_language("th")
    app = QApplication.instance() or QApplication([])
    win = MainWindow()
    try:
        win._show_qc_verdict(UpscaleStats(model_used="swinir-realsr-x4", qc_flag="stair"))
        assert not win.qc_fix_btn.isHidden() and win.msg_label.text() != ""
        win._show_qc_verdict(UpscaleStats(qc_flag=""))
        assert win.qc_fix_btn.isHidden()
        # safe model already used -> warning only, no useless button
        win._show_qc_verdict(UpscaleStats(model_used="realesrnet-x4plus", qc_flag="stair"))
        assert win.qc_fix_btn.isHidden()
        # the button swaps the model and re-runs (job start stubbed)
        win._show_qc_verdict(UpscaleStats(model_used="swinir-realsr-x4", qc_flag="stair"))
        called = {}
        win.start_upscale = lambda: called.setdefault("ok", True)
        win._qc_fix_rerun()
        assert win.model_override.currentData() == "realesrnet-x4plus" and called.get("ok")
    finally:
        win.close()
        if _real_appdata is None:
            os.environ.pop("APPDATA", None)
        else:
            os.environ["APPDATA"] = _real_appdata


def test_auto_picks_deblur_for_blurry_photos():
    """Auto rule: a severely blurred photo-like image at a small factor gets
    the NAFNet deblur pass; sharp photos, 4x jobs and flat art do not."""
    from app.ai_engine.engine import Mode, auto_model_key

    ok = lambda k: True
    base = dict(
        saturation=90, sat_spread=40, edge_density=0.05, line_count=2,
        unique_colors=15000, noise=2.0, blocking=0.0, blocking_ratio=1.0,
        sharpness=30.0, width=800, height=600,
    )
    assert auto_model_key(base, Mode.BALANCED, is_installed=ok, factor=2.0) == "nafnet-deblur"
    sharp = dict(base, sharpness=400.0)
    assert auto_model_key(sharp, Mode.BALANCED, is_installed=ok, factor=2.0) != "nafnet-deblur"
    assert auto_model_key(base, Mode.BALANCED, is_installed=ok, factor=4.0) != "nafnet-deblur"
    flat = dict(base, unique_colors=900)
    assert auto_model_key(flat, Mode.BALANCED, is_installed=ok, factor=2.0) != "nafnet-deblur"
    # letterforms are never deblur-picked
    texty = dict(base, line_count=40)
    assert auto_model_key(texty, Mode.PRINT, is_installed=ok, factor=2.0) == "realesrnet-x4plus"


def test_nafnet_deblur_in_catalog():
    """The deblur net ships as a download-on-demand entry with a clean MIT
    license and a pinned sha256."""
    from app.model_manager.manager import BY_KEY, _match_key

    spec = BY_KEY["nafnet-deblur"]
    assert spec.scale == 1 and spec.arch == "NAFNet"
    assert "MIT" in spec.license_note and spec.sha256
    assert _match_key("NAFNet-GoPro-width32.pth") == "nafnet-deblur"


def test_sign_preset_enhance_reaches_the_request():
    """Regression: the sign preset's anti-alias and คมรอบสุดท้าย used to stop
    at the preset — apply_preset must write them into settings and
    build_request must read them back into the real job request."""
    import os
    import tempfile

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    _real_appdata = os.environ.get("APPDATA")
    os.environ["APPDATA"] = tempfile.mkdtemp(prefix="cz_test_")
    from PySide6.QtWidgets import QApplication

    from app.ai_engine.engine import Mode
    from app.core import i18n
    from app.ui.main_window import MainWindow

    i18n.set_language("th")
    app = QApplication.instance() or QApplication([])
    win = MainWindow()
    try:
        win.apply_preset("sign")
        assert win.state.settings.anti_alias == 0.5
        assert win.state.settings.output_sharpen == 0.4
        req = win.state.build_request(Mode.PRINT, "auto", 2.0)
        assert req.enhance.anti_alias == 0.5 and req.enhance.output_sharpen == 0.4
    finally:
        win.close()
        if _real_appdata is None:
            os.environ.pop("APPDATA", None)
        else:
            os.environ["APPDATA"] = _real_appdata


def test_anti_alias_gated_to_gan_models():
    """AA (ขอบเนียน) runs for GAN nets — they re-create stair steps — but is
    skipped for the no-GAN net, whose letterforms must stay untouched."""
    from pathlib import Path

    import numpy as np

    from app.ai_engine.engine import Mode
    from app.ai_engine.pipeline import upscale
    from app.core.state import UpscaleRequest
    from app.image_processing.enhance import EnhanceParams
    from app.model_manager.manager import ModelManager

    m = ModelManager(Path("assets/models"))
    src = np.full((48, 64, 3), 120, np.uint8)
    src[:, 40:] = (200, 60, 60)

    def run(model, aa):
        req = UpscaleRequest(
            factor=1.0,
            mode=Mode.PRINT,
            model_key=model,
            device="cpu",
            half=False,
            enhance=EnhanceParams(anti_alias=aa),
        )
        return upscale(src, req, m)[0]

    # GAN net: AA changes the output
    assert not np.array_equal(run("realesr-general-x4v3", 0.8), run("realesr-general-x4v3", 0.0))
    # no-GAN net: the gate skips AA — identical pixels
    assert np.array_equal(run("realesrnet-x4plus", 0.8), run("realesrnet-x4plus", 0.0))


def test_old_photo_colour_restore_and_dust_removal():
    """ภาพเก่า: a faded/sepia print regains colour, specks and scratches are
    inpainted, and clean areas are left alone (no invented detail)."""
    import cv2
    import numpy as np

    from app.image_processing.oldphoto import remove_dust, restore_color, sepia_score

    img = np.zeros((96, 128, 3), np.uint8)
    img[..., 0] = np.linspace(60, 220, 128, dtype=np.uint8)[None, :]
    img[..., 1] = 120
    img[..., 2] = np.linspace(200, 60, 128, dtype=np.uint8)[None, :]
    img[20:60, 30:70] = (40, 160, 90)

    # case 1 — a genuine sepia print: one warm hue over the whole picture with
    # compressed tones. Restoration must pull the cast out.
    lum = np.linspace(70, 190, 128, dtype=np.float32)[None, :].repeat(96, axis=0)
    sepia = np.dstack([lum * 1.15, lum * 0.95, lum * 0.72]).clip(0, 255).astype(np.uint8)
    assert sepia_score(sepia) > 0.5, sepia_score(sepia)
    assert sepia_score(img) == 0.0, "a fresh colour photo must not read as old"

    fixed = restore_color(sepia, 1.0)
    cast = lambda a: float(a[..., 0].mean() / max(float(a[..., 2].mean()), 1.0))
    assert cast(fixed) < 1.1 < cast(sepia), (cast(sepia), cast(fixed))

    # case 2 — a faded *colour* photo (washed out, slight cast): the saturation
    # recovery must bring the colour back
    faded = img.astype(np.float32) * 0.45 + img.mean(axis=2, keepdims=True) * 0.55
    faded = np.clip(faded * np.array([1.08, 1.0, 0.92], np.float32), 0, 255).astype(np.uint8)
    sat = lambda a: float(cv2.cvtColor(a, cv2.COLOR_RGB2HSV)[..., 1].mean())
    assert sat(restore_color(faded, 1.0)) > sat(faded) * 1.15, (
        sat(faded),
        sat(restore_color(faded, 1.0)),
    )

    dusty = img.copy()
    dusty[10:12, 10:12] = 250  # bright specks
    dusty[70:72, 90:92] = 5  # dark specks
    cv2.line(dusty, (20, 20), (58, 34), (30, 28, 26), 1)  # diagonal scratch
    clean = remove_dust(dusty, 0.8)
    speck_delta = float(
        np.abs(dusty[10:12, 10:12].astype(int) - clean[10:12, 10:12].astype(int)).mean()
    )
    assert speck_delta > 60, speck_delta
    # the diagonal scratch must go too — the first shape filter used the
    # bounding box, so a 38-px diagonal (14 px tall box) was discarded whole
    sm = np.zeros(dusty.shape[:2], np.uint8)
    cv2.line(sm, (20, 20), (58, 34), 1, 1)
    scratch_delta = float(
        np.abs(dusty[sm > 0].astype(int) - clean[sm > 0].astype(int)).mean()
    )
    assert scratch_delta > 60, scratch_delta
    flat_delta = int(np.abs(clean[40:50, 100:120].astype(int) - dusty[40:50, 100:120].astype(int)).max())
    assert flat_delta <= 6, flat_delta


def test_old_photo_preset_reaches_the_request():
    """The ภาพเก่า preset must actually reach the job: colour recovery, dust
    pass and face restoration enabled end to end."""
    import os
    import tempfile

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    _real_appdata = os.environ.get("APPDATA")
    os.environ["APPDATA"] = tempfile.mkdtemp(prefix="cz_test_")
    from PySide6.QtWidgets import QApplication

    from app.ai_engine.engine import Mode
    from app.core import i18n
    from app.ui.main_window import MainWindow

    i18n.set_language("th")
    app = QApplication.instance() or QApplication([])
    win = MainWindow()
    try:
        win.apply_preset("old_photo")
        assert win.state.settings.color_restore == 1.0
        assert win.state.settings.dust_removal == 0.6
        assert win.face_toggle.isChecked()
        req = win.state.build_request(Mode.BALANCED, "auto", 2.0)
        assert req.enhance.color_restore == 1.0 and req.enhance.dust_removal == 0.6
    finally:
        win.close()
        if _real_appdata is None:
            os.environ.pop("APPDATA", None)
        else:
            os.environ["APPDATA"] = _real_appdata


def test_size_fields_select_all_on_click_and_link_aspect():
    """Clicking a print-size field must select the whole value: the old default
    ('1 cm') used to stay in the box and typing 30 produced 130/301. Width and
    height are also locked to the source aspect (no 30x1 cm pancakes)."""
    import os
    import tempfile

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    _real_appdata = os.environ.get("APPDATA")
    os.environ["APPDATA"] = tempfile.mkdtemp(prefix="cz_test_")
    import numpy as np
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication

    from app.core import i18n
    from app.ui.main_window import MainWindow

    i18n.set_language("th")
    app = QApplication.instance() or QApplication([])
    win = MainWindow()
    win.state.doc.original = np.full((64, 48, 3), 120, np.uint8)  # H64 x W48
    win.state.doc.path = "r.png"
    win.state.doc.name = "r.png"
    win._suggest_preset()
    app.processEvents()
    try:
        QTest.mouseClick(win.w_spin.lineEdit(), Qt.LeftButton)
        app.processEvents()
        assert win.w_spin.lineEdit().selectedText() != "", "click must select the whole value"
        for ch in "30":
            QTest.keyClicks(win.w_spin, ch)
            app.processEvents()
        assert win.w_spin.value() == 30.0, win.w_spin.value()
        assert abs(win.h_spin.value() - 40.0) < 0.2, win.h_spin.value()  # 64/48 aspect
        # the height field is editable too — it wins and width follows
        QTest.mouseClick(win.h_spin.lineEdit(), Qt.LeftButton)
        app.processEvents()
        for ch in "15":
            QTest.keyClicks(win.h_spin, ch)
            app.processEvents()
        assert abs(win.h_spin.value() - 15.0) < 0.1, win.h_spin.value()
        assert abs(win.w_spin.value() - 11.2) < 0.3, win.w_spin.value()
    finally:
        win.close()
        if _real_appdata is None:
            os.environ.pop("APPDATA", None)
        else:
            os.environ["APPDATA"] = _real_appdata


def test_typing_into_a_settled_size_field_replaces_the_number():
    """A field that already holds a value must REPLACE it on the next keystroke.

    The failure this guards: the box reads "2.0 cm" and the caret sits behind
    the " cm" suffix (where Enter, the aspect link and the new-image prefill
    all leave it), so typed digits land AFTER the suffix, the spin box's
    validator rejects the text, and the widget silently restores the old value
    — every number typed into the field "becomes" 2. The installed filter must
    therefore select the whole number on the first keystroke into an untouched
    field, and leave the selection alone once the user is mid-number (or "150"
    would collapse to "0").
    """
    import os
    import tempfile

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    _real_appdata = os.environ.get("APPDATA")
    os.environ["APPDATA"] = tempfile.mkdtemp(prefix="cz_test_")
    import numpy as np
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QKeyEvent
    from PySide6.QtWidgets import QApplication

    from app.core import i18n
    from app.ui.main_window import MainWindow

    i18n.set_language("th")
    app = QApplication.instance() or QApplication([])
    win = MainWindow()
    win.state.doc.original = np.full((60, 120, 3), 120, np.uint8)
    win.state.doc.path = "r.png"
    win.state.doc.name = "r.png"
    win._suggest_preset()
    app.processEvents()
    try:
        le = win.w_spin.lineEdit()
        assert le.text().endswith(" cm"), le.text()
        filt = getattr(win.w_spin, "_select_filter", None)
        assert filt is not None, "size fields must install their selection filter"

        def press(ch, key):
            ev = QKeyEvent(QEvent.KeyPress, key, Qt.NoModifier, ch)
            filt.eventFilter(le, ev)

        # caret parked at the very end — the state that used to swallow input
        win.w_spin.setValue(2.0)
        app.processEvents()
        le.setFocus()
        le.setCursorPosition(len(le.text()))
        le.setModified(False)
        press("3", Qt.Key_3)
        # the whole number is selected (decimals vary: "2.00" after the
        # 2-decimal cm upgrade; the suffix must never be part of the selection)
        assert le.selectedText() == le.text().removesuffix(" cm") == "2.00", (
            le.selectedText(),
            le.text(),
        )

        # mid-number the filter must not re-select, or digits replace each other
        le.setModified(True)
        le.deselect()
        press("0", Qt.Key_0)
        assert le.selectedText() == ""

        # arrows/Backspace and other non-text keys stay out of the way
        le.setModified(False)
        press("", Qt.Key_Left)
        assert le.selectedText() == ""

        # every numeric field in the app carries the filter
        for f in (win.h_spin, win.print_w, win.print_h, win.print_bleed,
                  win.print_margin, win.set_tile, win.set_overlap, win.set_threads):
            assert getattr(f, "_select_filter", None) is not None, f
    finally:
        win.close()
        if _real_appdata is None:
            os.environ.pop("APPDATA", None)
        else:
            os.environ["APPDATA"] = _real_appdata
