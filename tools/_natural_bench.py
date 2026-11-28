"""Can the finishing stack get sharper AND more natural at the same time?

The shipped finishing stack (edge_enhance -> _sharpen -> output_sharpen)
unsharps each RGB channel separately in gamma-encoded sRGB. Three classic
upgrades are measured against it, on the letterform sign board and the photo
proxy, with everything else in the pipeline frozen:

  luma         unsharp only the Y channel, chroma untouched — RGB-space unsharp
               overshoots every channel on its own and paints colour fringes
               (magenta/cyan) on red/white and yellow/blue edges
  linear       unsharp in linear light — sRGB overshoot is not uniform across
               brightness (dark edges get pushed harder than light ones)
  rgb+clamp    shipped stack + a halo clamp: overshoot past the local plateau
               capped at k * local range — measured and DROPPED: the halo that
               remains after the x0.3 text-path scaling is baked by the model
               itself, so clamping the finishing only ate sharpness
  TTA=4        model-side reference: 4-transform self-ensemble, averaged —
               the slow-but-free quality knob the UI already exposes

Metrics vs the sharp original (output brought back to ground-truth size):
  edge_px   10->90% transition width; smaller = crisper
  halo%     overshoot past the step ends; smaller = no glow
  psnr      overall fidelity
  chroma    psnr of the CrCb channels alone; higher = no colour fringing
  sharp     Laplacian variance (perceived crispness)

Run: .venv/Scripts/python.exe tools/_natural_bench.py
"""
from __future__ import annotations

import copy
import sys
import time
from pathlib import Path

sys.path.insert(0, ".")

import cv2
import numpy as np

import app.image_processing.enhance as enh
from app.ai_engine.engine import Mode, UpscaleRequest, cv2_resize_to
from app.ai_engine.pipeline import upscale
from app.core.presets import BY_KEY, enhance_params
from app.model_manager.manager import ModelManager
from tools._text_sharp_bench import (
    degrade,
    edge_metrics,
    letterform_board,
    photo_like,
    psnr,
    sharpness,
    strip,
)

MODEL = "realesrnet-x4plus"
DPI = 300.0
OUT = Path("build/_natural")
OUT.mkdir(parents=True, exist_ok=True)
VARIANTS = ("rgb", "luma", "linear")


# ---------------------------------------------------------------- helpers
def _dpi_sigma() -> float:
    return min(2.2, max(0.7, DPI / 220.0))


def _edge_mask_gray(g: np.ndarray, floor: float = 0.0) -> np.ndarray:
    """Same math as enh._edge_mask but on a ready-made grey plane."""
    gx = cv2.Sobel(g, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(g, cv2.CV_32F, 0, 1, ksize=3)
    mag = cv2.GaussianBlur(cv2.magnitude(gx, gy), (0, 0), 1.0)
    lo, hi = np.percentile(mag, 60), np.percentile(mag, 97)
    m = np.clip((mag - lo) / max(hi - lo, 1e-6), 0.0, 1.0)
    return (floor + (1.0 - floor) * m)[..., None]


def _clamp_ref(out_f: np.ndarray, ref, k: float) -> np.ndarray:
    """Cap overshoot past the local plateau at k * local range.

    The plateau comes from a RING (3x3 minus the centre): a neighbourhood max
    that includes the overshooting pixel itself would just cap at the
    overshoot — the bug that made the first clamp row a no-op.
    """
    ref8 = np.clip(ref, 0, 255).astype(np.uint8)
    ring = np.array([[1, 1, 1], [1, 0, 1], [1, 1, 1]], np.uint8)
    lo = cv2.erode(ref8, ring).astype(np.float32)
    hi = cv2.dilate(ref8, ring).astype(np.float32)
    rng = hi - lo
    return np.clip(out_f, lo - k * rng, hi + k * rng)


def _to_linear(img: np.ndarray) -> np.ndarray:
    x = np.clip(img.astype(np.float32) / 255.0, 0, 1)
    return np.where(x <= 0.04045, x / 12.92, ((x + 0.055) / 1.055) ** 2.4)


def _to_srgb8(lin: np.ndarray) -> np.ndarray:
    x = np.clip(lin, 0.0, 1.0)
    s = np.where(x <= 0.0031308, x * 12.92, 1.055 * np.power(x, 1 / 2.4) - 0.055)
    return (s * 255.0 + 0.5).astype(np.uint8)


def chroma_psnr(a: np.ndarray, b: np.ndarray) -> float:
    """PSNR of the CrCb planes alone — the colour-fringing meter."""
    ca = cv2.cvtColor(a, cv2.COLOR_RGB2YCrCb)[..., 1:].astype(np.float64)
    cb = cv2.cvtColor(b, cv2.COLOR_RGB2YCrCb)[..., 1:].astype(np.float64)
    mse = float(np.mean((ca - cb) ** 2))
    return 99.0 if mse <= 1e-9 else 10.0 * np.log10(255.0**2 / mse)


# ---------------------------------------------------------------- stacks
def finish(img: np.ndarray, variant: str, a_edge: float, a_sharp: float, a_out: float, skin: float = 0.5):
    """edge_enhance -> _sharpen -> output_sharpen in the variant's space.

    'rgb' calls the shipped functions verbatim; the others reimplement the
    same three passes (same gates, same sigmas) differing ONLY in the space
    the unsharp works in, so the comparison isolates one variable.
    """
    if "+" in variant:  # shipped space + halo clamp
        space, k = variant.split("+", 1)
        k = float(k.replace("clamp", ""))
    else:
        space, k = variant, 0.0

    if space == "rgb":
        # production path: the whole family fused into one float luma session
        p = enh.EnhanceParams(
            edge_enhance=a_edge,
            sharpen=a_sharp,
            output_sharpen=a_out,
            output_dpi=DPI if a_out > 0 else 0.0,
            skin_protect=skin,
        )
        return enh.finishing(img, p, use_ai=True)

    if space == "luma":
        ycrcb = cv2.cvtColor(img, cv2.COLOR_RGB2YCrCb)
        y = ycrcb[..., 0].astype(np.float32)
        skin_m = enh._skin_mask(img) * skin + (1 - skin)
        # pass 1 — edge_enhance (absdiff gate), sigma 1.0
        y_in = y
        blur = cv2.GaussianBlur(y, (0, 0), 1.0)
        diff = y - blur
        g = np.clip(np.abs(diff) / (np.abs(diff).max() + 1e-6) * 3.0, 0, 1)
        y = y + diff * a_edge * g
        if k:
            y = _clamp_ref(y, y_in, k)
        # pass 2 — _sharpen (edge mask x skin), sigma 1.0
        y_in = y
        blur = cv2.GaussianBlur(y, (0, 0), 1.0)
        diff = y - blur
        m = _edge_mask_gray(y)[..., 0] * (skin_m[..., 0] if skin > 0 else 1.0)
        y = y + diff * a_sharp * m
        if k:
            y = _clamp_ref(y, y_in, k)
        # pass 3 — output_sharpen (edge mask, floor 0.1), DPI sigma
        y_in = y
        blur = cv2.GaussianBlur(y, (0, 0), _dpi_sigma())
        diff = y - blur
        m = _edge_mask_gray(y, floor=0.1)[..., 0]
        y = np.clip(y + diff * a_out * m, 0, 255)
        if k:
            y = _clamp_ref(y, y_in, k)
        ycrcb[..., 0] = (y + 0.5).astype(np.uint8)
        return cv2.cvtColor(ycrcb, cv2.COLOR_YCrCb2RGB)

    # linear light
    lin = _to_linear(img) * 255.0
    # pass 1 — edge_enhance (absdiff gate, as shipped but in linear light)
    blur = cv2.GaussianBlur(lin, (0, 0), 1.0)
    diff = lin - blur
    ad = cv2.cvtColor(np.clip(np.abs(diff), 0, 255).astype(np.uint8), cv2.COLOR_RGB2GRAY).astype(np.float32)
    g = np.clip(ad / (ad.max() + 1e-6) * 3.0, 0, 1)
    lin = lin + diff * a_edge * g[..., None]
    # pass 2 — _sharpen (edge mask x skin)
    blur = cv2.GaussianBlur(lin, (0, 0), 1.0)
    diff = lin - blur
    m = _edge_mask_gray(cv2.cvtColor(np.clip(lin, 0, 255).astype(np.uint8), cv2.COLOR_RGB2GRAY))
    skin_m = enh._skin_mask(img) * skin + (1 - skin)
    lin = lin + diff * a_sharp * m * (skin_m if skin > 0 else 1.0)
    # pass 3 — output_sharpen
    blur = cv2.GaussianBlur(lin, (0, 0), _dpi_sigma())
    diff = lin - blur
    m = _edge_mask_gray(cv2.cvtColor(np.clip(lin, 0, 255).astype(np.uint8), cv2.COLOR_RGB2GRAY), floor=0.1)
    lin = lin + diff * a_out * m
    return _to_srgb8(lin / 255.0)


# ---------------------------------------------------------------- pipeline
def run_pipeline(src: np.ndarray, tta: int = 0):
    """Full app pipeline with the finishing stack zeroed out."""
    mgr = ModelManager(Path("assets/models"))
    e = copy.copy(enhance_params(BY_KEY["sign"]))
    e.sharpen = 0.0
    e.edge_enhance = 0.0
    e.output_sharpen = 0.0
    e.output_dpi = 0.0
    req = UpscaleRequest(
        factor=4,
        mode=Mode.PRINT,
        model_key=MODEL,
        ai_strength=1.0,
        text_protection=True,
        enhance=e,
        tta=tta,
    )
    t0 = time.perf_counter()
    out, _stats = upscale(src, req, mgr)
    return out, time.perf_counter() - t0


# ---------------------------------------------------------------- driver
def board_run(gt: np.ndarray, name: str, mult: float):
    src = degrade(gt, 4)
    tgt = (src.shape[1] * 4, src.shape[0] * 4)
    pre, dt = run_pipeline(src)
    pre_t, dt_t = run_pipeline(src, tta=4)
    p = enhance_params(BY_KEY["sign"])
    a_edge, a_sharp, a_out = p.edge_enhance * mult, p.sharpen * mult, p.output_sharpen * mult
    print(f"\n===== {name} =====  src {src.shape[1]}x{src.shape[0]}  "
          f"finishing x{mult:.2f} (edge {a_edge:.3f} / sharp {a_sharp:.3f} / out {a_out:.3f})")
    print(f"  {'variant':<16}{'sharp':>9}{'edge_px':>9}{'halo%':>8}{'psnr':>8}{'chroma':>8}")
    outs = {}
    for v in VARIANTS:
        out = cv2_resize_to(finish(pre, v, a_edge, a_sharp, a_out), *tgt)
        outs[v] = out
        w_px, halo, _n = edge_metrics(gt, out)
        print(f"  {v:<16}{sharpness(out):>9.1f}{w_px:>9.2f}{halo:>8.1f}"
              f"{psnr(out, gt):>8.2f}{chroma_psnr(out, gt):>8.2f}")
    out_t = cv2_resize_to(finish(pre_t, "rgb", a_edge, a_sharp, a_out), *tgt)
    w_px, halo, _n = edge_metrics(gt, out_t)
    print(f"  {'TTA=4 + rgb':<16}{sharpness(out_t):>9.1f}{w_px:>9.2f}{halo:>8.1f}"
          f"{psnr(out_t, gt):>8.2f}{chroma_psnr(out_t, gt):>8.2f}   ({dt:.1f}s -> {dt_t:.1f}s)")
    # eyeball strip: production vs the challengers
    items = [("sharp original", gt)] + [(v, outs[v]) for v in ("rgb", "luma", "linear")]
    h, w = gt.shape[:2]
    strip(items, OUT / f"{name}_crop.png", crop=(int(w * 0.02), int(h * 0.22), int(w * 0.52), int(h * 0.72)))
    strip(items, OUT / f"{name}_full.png")


def main():
    board_run(letterform_board(), "letterform_sign", 0.3)  # text path: pipeline scales the stack x0.3
    board_run(photo_like(), "photo_proxy", 1.0)            # photo path: full stack
    print("\nread: same or smaller edge_px with lower halo% and higher chroma = sharper AND more natural.")


if __name__ == "__main__":
    main()
