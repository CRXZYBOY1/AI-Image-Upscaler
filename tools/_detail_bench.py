"""Can we push sharper — and do gradients / shadow detail survive?

Part A — gradient & shadow boards through the real pipeline. The sharp board
is degraded like a customer file (area-downscale + softness + JPEG q72),
upscaled by the shipped pipeline, and measured against the board we hold:

  banding   largest single-column jump relative to the local slope on the
            ramp; a smooth ramp sits ~2-3, posterized bands jump 5-10
  levels    distinct 8-bit values on the ramp — posterization eats these
  lift      mean level shift inside the dark region (did black lift?)
  detail    Laplacian variance inside the dark region (shadow texture kept?)
  psnr      whole-board fidelity (dark-region psnr for the shadow board)

Part B — finishing sweep with the fused luma session. The current amounts
were calibrated against the OLD stack whose halo climbed steeply; with the
session holding halo down, the sweet spot may sit higher. Sweeps the sign
preset's multiplier (0.30 = what production runs on the letterform path)
and reports edge_px / halo% / psnr — the same read as _sharp_curve.

Run: .venv/Scripts/python.exe tools/_detail_bench.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, ".")

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

import app.image_processing.enhance as enh
from app.ai_engine.engine import cv2_resize_to
from app.core.presets import BY_KEY, enhance_params
from app.image_processing.enhance import EnhanceParams
from tools._natural_bench import run_pipeline
from tools._text_sharp_bench import degrade, edge_metrics, letterform_board, psnr, sharpness

OUT = Path("build/_natural")
DPI = 300.0


# ---------------------------------------------------------------- boards
def gradient_board(w: int = 800, h: int = 400) -> np.ndarray:
    """Two print-shop gradients: a neutral ramp (top half) and the
    yellow->red banner fade (bottom half) — the things that band first."""
    img = Image.new("RGB", (w, h))
    d = ImageDraw.Draw(img)
    half = h // 2
    for x in range(w):
        v = int(round(255 * x / (w - 1)))
        d.line([(x, 0), (x, half - 1)], fill=(v, v, v))
        t = x / (w - 1)
        d.line(
            [(x, half), (x, h - 1)],
            fill=(int(round(250 * (1 - t) + 200 * t)), int(round(205 * (1 - t))), 0),
        )
    return np.array(img)


def shadow_board(w: int = 800, h: int = 400, seed: int = 5) -> np.ndarray:
    """A deep-shadow scene: levels 8..48 with fabric-like texture and
    barely-visible dark objects — the detail that JPEG crushes first."""
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    base = 8.0 + 40.0 * (xx / (w - 1))
    texture = cv2.GaussianBlur(rng.normal(0, 7.0, (h, w)).astype(np.float32), (3, 3), 0.8)
    base = base + 0.6 * texture
    for cx, cy, r, lvl in ((200, 200, 60, 26), (420, 180, 50, 34), (620, 220, 70, 42)):
        m = ((xx - cx) ** 2 + (yy - cy) ** 2) <= r * r
        base[m] = lvl + 0.4 * texture[m]
    g = np.clip(base, 0, 255).astype(np.uint8)
    return np.dstack([g] * 3)


# ---------------------------------------------------------------- metrics
def banding(img: np.ndarray, x0: int, x1: int, y0: int, y1: int) -> tuple[float, int]:
    """(jump ratio, distinct levels) on a ramp region: the largest
    single-column jump vs the local slope, and the ramp's level count."""
    g = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY).astype(np.float32)
    prof = g[y0:y1, x0:x1].mean(axis=0)
    d = np.diff(prof)
    med = float(np.median(np.abs(d))) + 1e-6
    return float(np.max(np.abs(d)) / med), int(len(np.unique(np.round(prof))))


def shadow_metrics(gt: np.ndarray, out: np.ndarray) -> dict:
    """Dark-region fidelity: black lift, texture kept, dark-region psnr."""
    g_gt = cv2.cvtColor(gt, cv2.COLOR_RGB2GRAY).astype(np.float32)
    g_out = cv2.cvtColor(out, cv2.COLOR_RGB2GRAY).astype(np.float32)
    dark = g_gt < 60
    lift = float(g_out[dark].mean() - g_gt[dark].mean())
    det_gt = float(cv2.Laplacian(g_gt, cv2.CV_32F)[dark].var())
    det_out = float(cv2.Laplacian(g_out, cv2.CV_32F)[dark].var())
    mse = float(np.mean((g_out[dark] - g_gt[dark]) ** 2))
    dark_psnr = 99.0 if mse <= 1e-9 else 10.0 * np.log10(255.0**2 / mse)
    return {"lift": lift, "detail": det_out, "detail_gt": det_gt, "dark_psnr": dark_psnr}


def chroma_psnr(a: np.ndarray, b: np.ndarray) -> float:
    ca = cv2.cvtColor(a, cv2.COLOR_RGB2YCrCb)[..., 1:].astype(np.float64)
    cb = cv2.cvtColor(b, cv2.COLOR_RGB2YCrCb)[..., 1:].astype(np.float64)
    mse = float(np.mean((ca - cb) ** 2))
    return 99.0 if mse <= 1e-9 else 10.0 * np.log10(255.0**2 / mse)


# ---------------------------------------------------------------- part A
def part_a():
    for name, gt, preset_key in (
        ("gradient", gradient_board(), "sign"),
        ("shadow", shadow_board(), "photo"),
    ):
        src = degrade(gt, 4)
        tgt = (src.shape[1] * 4, src.shape[0] * 4)
        lanczos = cv2_resize_to(src, *tgt)
        print(f"\n===== {name} =====  src {src.shape[1]}x{src.shape[0]}  preset {preset_key}")

        def report(tag, out4x):
            out = cv2_resize_to(out4x, *tgt)
            if name == "gradient":
                # top ramp: rows 10..190 of the GT-space board
                jump, levels = banding(out, 20, tgt[0] - 20, 10, 190)
                print(f"  {tag:<18} jump {jump:>5.1f}x  levels {levels:>3d}  psnr {psnr(out, gt):>6.2f}  "
                      f"chroma {chroma_psnr(out, gt):>6.2f}  sharp {sharpness(out):>8.1f}")
            else:
                s = shadow_metrics(gt, out)
                print(f"  {tag:<18} lift {s['lift']:>+5.1f}  detail {s['detail']:>7.1f} (gt {s['detail_gt']:>7.1f})  "
                      f"dark psnr {s['dark_psnr']:>6.2f}  psnr {psnr(out, gt):>6.2f}  sharp {sharpness(out):>8.1f}")

        report("Lanczos 4x", lanczos)
        from app.ai_engine.pipeline import upscale
        from app.model_manager.manager import ModelManager

        for tta in (0, 4):
            from app.ai_engine.engine import Mode, UpscaleRequest

            mgr = ModelManager(Path("assets/models"))
            e = enhance_params(BY_KEY[preset_key])
            e.output_dpi = 0.0  # finishing separately measured in part B
            e.output_sharpen = 0.0
            e.sharpen = 0.0
            e.edge_enhance = 0.0
            req = UpscaleRequest(
                factor=4, mode=Mode.PRINT, model_key="realesrnet-x4plus",
                ai_strength=1.0, text_protection=True, enhance=e, tta=tta,
            )
            out4x, _stats = upscale(src, req, mgr)
            report(("pipeline (realesrnet)" if tta == 0 else "pipeline TTA=4"), out4x)
        print("  (gt banding: jump %.1fx  levels %d)" % banding(gt, 20, gt.shape[1] - 20, 10, gt.shape[0] // 2 - 10))


# ---------------------------------------------------------------- part B
def part_b():
    p = enhance_params(BY_KEY["sign"])
    for name, gt, mults in (
        ("letterform (production x0.30)", letterform_board(), (0.3, 0.5, 0.7, 1.0, 1.5)),
        ("photo (production x1.00)", None, (1.0, 1.5, 2.0)),
    ):
        if gt is None:
            from tools._text_sharp_bench import photo_like

            gt = photo_like()
        src = degrade(gt, 4)
        tgt = (src.shape[1] * 4, src.shape[0] * 4)
        pre, _dt = run_pipeline(src)
        print(f"\n===== sweep {name} =====  amounts edge {p.edge_enhance:.2f} / sharp {p.sharpen:.2f} / out {p.output_sharpen:.2f}")
        print(f"  {'x':<6}{'sharp':>9}{'edge_px':>9}{'halo%':>8}{'psnr':>8}{'chroma':>8}")
        for m in mults:
            fin = EnhanceParams(
                edge_enhance=p.edge_enhance * m,
                sharpen=p.sharpen * m,
                output_sharpen=p.output_sharpen * m,
                output_dpi=DPI if p.output_sharpen * m > 0 else 0.0,
                skin_protect=0.5,
            )
            out = cv2_resize_to(enh.finishing(pre, fin, use_ai=True), *tgt)
            w_px, halo, _n = edge_metrics(gt, out)
            print(f"  {m:<6.2f}{sharpness(out):>9.1f}{w_px:>9.2f}{halo:>8.1f}"
                  f"{psnr(out, gt):>8.2f}{chroma_psnr(out, gt):>8.2f}")
    print("\nread: sharper is worth it while edge_px keeps shrinking and halo/psnr barely move.")


def main():
    part_a()
    part_b()


if __name__ == "__main__":
    main()
