"""Which model gives the crispest LETTERFORM edges for print?

A shop signs lives or dies on the crispness of lettering, so every installed
SR model is judged on a synthetic sign board: the board is built at print size,
degraded exactly the way a customer's file arrives (area-downscale + sensor
softness + JPEG), then 4x by each model, and every output is measured against
the sharp original we still hold:

  sharp     Laplacian variance = total edge energy (the metric the app already
            uses); more is not automatically better — GAN ringing also raises it
  edge_px   median 10->90% transition width across strong edges; SMALLER = crisper
  halo %    mean overshoot past the edge endpoints as a share of the step size;
            SMALLER = cleaner (no glow/ring around the letters)
  psnr      fidelity to the sharp original over the whole board; higher = truer
  grid      8px JPEG-block hallucination ratio from the app's own QC check
  s         seconds for the whole board

The winning number is the one the shop owner can see: a narrow edge_px with a
small halo %. Writes PNG strips to build/_text_sharp/ for eyeballing.

Run: .venv/Scripts/python.exe tools/_text_sharp_bench.py
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, ".")

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from app.ai_engine.engine import ModelRunner, cv2_resize_to
from app.model_manager.manager import CATALOG

OUT = Path("build/_text_sharp")
OUT.mkdir(parents=True, exist_ok=True)
FONT_TH = "assets/fonts/LINESeedSansTH_Bd.ttf"


def sharpness(img: np.ndarray) -> float:
    g = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY) if img.ndim == 3 else img
    return float(cv2.Laplacian(g, cv2.CV_64F).var())


# ---------------------------------------------------------------- test charts
def letterform_board(w: int = 1000, h: int = 360) -> np.ndarray:
    """A flat-colour shop board: Thai + English lettering, logo bars, hard
    colour blocks and diagonals — the things a vinyl sign is actually made of."""
    img = Image.new("RGB", (w, h), (18, 92, 170))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, w, 48], fill=(250, 205, 20))  # hard step edge
    d.ellipse([w - 150, 80, w - 40, 190], fill=(250, 205, 20))
    d.polygon([(w - 110, 110), (w - 60, 170), (w - 130, 170)], fill=(18, 92, 170))
    d.text((40, 90), "ป้ายไวนิล", font=ImageFont.truetype(FONT_TH, 96), fill=(255, 255, 255))
    d.text((44, 240), "โทร 08X-XXX-XXXX  สติ๊กเกอร์ตัดรูป", font=ImageFont.truetype(FONT_TH, 34), fill=(250, 205, 20))
    d.text((520, 60), "CZ-UPSCALER", font=ImageFont.truetype(FONT_TH, 40), fill=(255, 255, 255))
    d.text((520, 110), "กว้าง 30 x สูง 15 ซม. 150 dpi", font=ImageFont.truetype(FONT_TH, 24), fill=(230, 230, 230))
    # thin bars (1-4 px) and diagonals: the strokes that break first
    for i, t in enumerate((1, 2, 3, 4)):
        d.rectangle([40 + i * 40, 330, 40 + i * 40 + t, 352], fill=(255, 255, 255))
        d.line([(300 + i * 90, 352), (330 + i * 90, 300)], fill=(250, 205, 20), width=t)
    # flat blocks with hard vertical steps (for the overshoot measurement)
    for i, col in enumerate(((220, 30, 30), (30, 160, 60), (240, 240, 240))):
        d.rectangle([600 + i * 120, 200, 600 + i * 120 + 100, 290], fill=col)
    return np.array(img)


def sticker_board(w: int = 800, h: int = 500) -> np.ndarray:
    img = Image.new("RGB", (w, h), (245, 245, 245))
    d = ImageDraw.Draw(img)
    d.ellipse([60, 60, w - 60, h - 60], fill=(20, 20, 20))
    d.ellipse([80, 80, w - 80, h - 80], outline=(255, 255, 255), width=6)
    d.text((170, 150), "SHOP", font=ImageFont.truetype(FONT_TH, 110), fill=(255, 255, 255))
    d.text((150, 290), "สติ๊กเกอร์ตัดรูป", font=ImageFont.truetype(FONT_TH, 44), fill=(255, 255, 255))
    d.text((170, 360), "TEL. 08X-XXX-XXXX", font=ImageFont.truetype(FONT_TH, 30), fill=(200, 200, 200))
    return np.array(img)


def photo_like(w: int = 640, h: int = 420, seed: int = 3) -> np.ndarray:
    """Synthetic stand-in for a photo: smooth gradients, soft shapes, fine
    texture and sensor noise (a proxy — noted in the report)."""
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    base = np.stack(
        [120 + 70 * np.sin(xx / 140.0), 90 + 60 * np.cos(yy / 110.0), 60 + 50 * np.sin((xx + yy) / 90.0)],
        axis=-1,
    )
    for cx, cy, r, col in ((160, 150, 90, (200, 120, 60)), (430, 260, 70, (60, 90, 150)), (520, 120, 50, (150, 200, 90))):
        m = ((xx - cx) ** 2 + (yy - cy) ** 2) <= r * r
        base[m] = 0.6 * base[m] + 0.4 * np.array(col, np.float32)
    texture = cv2.GaussianBlur(rng.normal(128, 40, (h, w)).astype(np.float32), (3, 3), 0.8)
    base = base + 0.35 * (texture[..., None] - 128)
    return np.clip(base + rng.normal(0, 4, base.shape), 0, 255).astype(np.uint8)


def degrade(img: np.ndarray, factor: int = 4) -> np.ndarray:
    """What a customer actually sends: saved far too small, then JPEG."""
    h, w = img.shape[:2]
    small = cv2.resize(img, (w // factor, h // factor), interpolation=cv2.INTER_AREA)
    small = cv2.GaussianBlur(small, (3, 3), 0.6)
    ok, enc = cv2.imencode(".jpg", cv2.cvtColor(small, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, 72])
    return cv2.cvtColor(cv2.imdecode(enc, cv2.IMREAD_COLOR), cv2.COLOR_BGR2RGB) if ok else small


# ---------------------------------------------------------------- measurements
def edge_metrics(gt: np.ndarray, out: np.ndarray, max_samples: int = 3000):
    """Edge width (10->90%) and overshoot, measured on edges found in the sharp
    ground truth and read at the same coordinates in the model output."""
    gg = cv2.cvtColor(gt, cv2.COLOR_RGB2GRAY).astype(np.float32)
    go = cv2.cvtColor(out, cv2.COLOR_RGB2GRAY).astype(np.float32)
    dy = cv2.Sobel(gg, cv2.CV_32F, 0, 1, 3)
    strong = np.abs(dy) > np.percentile(np.abs(dy), 99.5)
    ys, xs = np.nonzero(strong)
    widths, halos = [], []
    for y, x in zip(ys, xs):
        if y < 5 or y > gg.shape[0] - 6 or x < 2 or x > gg.shape[1] - 3:
            continue
        above, below = gg[y - 5:y - 2, x], gg[y + 3:y + 6, x]
        v_hi, v_lo = float(above.mean()), float(below.mean())
        if abs(v_hi - v_lo) < 40 or above.std() > 3 or below.std() > 3:
            continue  # not a clean isolated step
        prof = go[y - 5:y + 6, x]
        lo_v, hi_v = min(v_hi, v_lo), max(v_hi, v_lo)
        step = hi_v - lo_v
        if step <= 0:
            continue
        # 10->90% transition width in output pixels
        inside = np.clip((prof - lo_v) / step, 0, 1)
        if (inside > 0.1).any() and (inside < 0.9).any():
            widths.append(float((inside >= 0.1).sum() - (inside >= 0.9).sum() + 1))
        # overshoot past both ends of the step, as a share of the step
        over = max(0.0, float(prof.max()) - hi_v) + max(0.0, lo_v - float(prof.min()))
        halos.append(over / step * 100.0)
        if len(widths) >= max_samples:
            break
    return (
        float(np.median(widths)) if widths else float("nan"),
        float(np.mean(halos)) if halos else float("nan"),
        len(widths),
    )


def psnr(a: np.ndarray, b: np.ndarray) -> float:
    mse = float(np.mean((a.astype(np.float64) - b.astype(np.float64)) ** 2))
    return 99.0 if mse <= 1e-9 else 10.0 * np.log10(255.0 ** 2 / mse)


def strip(items, path: Path, crop=None):
    h = max(im.shape[0] for _, im in items)
    tiles = []
    for name, im in items:
        if crop:
            x0, y0, x1, y1 = crop
            im = im[y0:y1, x0:x1]
        if im.shape[0] != h and not crop:
            im = cv2_resize_to(im, int(round(im.shape[1] * h / im.shape[0])), h)
        bgr = cv2.cvtColor(im, cv2.COLOR_RGB2BGR)
        tiles.append(cv2.copyMakeBorder(bgr, 26, 4, 4, 4, cv2.BORDER_CONSTANT, value=(24, 24, 24)))
    board = np.hstack(tiles)
    x = 10
    for name, _ in items:
        cv2.putText(board, name[:26], (x, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1, cv2.LINE_AA)
        x += (items[0][1].shape[1] if not crop else crop[2] - crop[0]) + 8
    cv2.imwrite(str(path), board)
    print(f"  wrote {path}")


# ---------------------------------------------------------------- driver
def device() -> str:
    try:
        import torch

        return "cuda:0" if torch.cuda.is_available() else "cpu"
    except Exception:
        return "cpu"


def bench(chart: np.ndarray, name: str, factor: int = 4):
    src = degrade(chart, factor)
    gt = chart
    tgt = (src.shape[1] * factor, src.shape[0] * factor)
    lanczos = cv2_resize_to(src, *tgt)
    print(f"\n===== {name} =====")
    print(f"customer file {src.shape[1]}x{src.shape[0]} -> target {tgt[0]}x{tgt[1]}   device={device()}")
    rows = []
    items = [("Lanczos 4x", lanczos)]
    l_ref = sharpness(lanczos)
    for desc in CATALOG:
        key = desc.key
        if getattr(desc, "scale", 4) != factor:
            continue  # this bench compares same-scale SR nets only
        from app.model_manager.manager import ModelManager

        mgr = ModelManager(Path("assets/models"))
        if not mgr.is_installed(key):
            print(f"  skip {key}: not installed")
            continue
        try:
            r = ModelRunner(mgr, key, device(), half=True)
        except Exception as e:
            print(f"  skip {key}: {type(e).__name__}: {str(e)[:80]}")
            continue
        t0 = time.perf_counter()
        out = r(src)
        dt = time.perf_counter() - t0
        del r
        try:
            import torch

            torch.cuda.empty_cache()
        except Exception:
            pass
        out = cv2_resize_to(out, *tgt)
        items.append((key[:22], out))
        w_px, halo, n = edge_metrics(gt, out)
        rows.append(
            dict(
                key=key,
                sharp=sharpness(out),
                ratio=sharpness(out) / l_ref,
                w=w_px,
                halo=halo,
                n=n,
                psnr=psnr(out, gt),
                s=dt,
            )
        )
    print(f"  {'model':<24}{'sharp':>10}{'vs lanc':>9}{'edge_px':>9}{'halo%':>8}{'n':>6}{'psnr':>8}{'s':>7}")
    for r in rows:
        print(
            f"  {r['key']:<24}{r['sharp']:>10.1f}{r['ratio']:>9.2f}{r['w']:>9.2f}"
            f"{r['halo']:>8.1f}{r['n']:>6d}{r['psnr']:>8.2f}{r['s']:>7.2f}"
        )
    w_px, halo, n = edge_metrics(gt, lanczos)
    print(
        f"  {'Lanczos 4x (no AI)':<24}{l_ref:>10.1f}{1.00:>9.2f}{w_px:>9.2f}{halo:>8.1f}{n:>6d}"
        f"{psnr(lanczos, gt):>8.2f}{0.0:>7.2f}"
    )
    if items:
        h, w = gt.shape[:2]
        strip(items, OUT / f"{name}_full.png")
        # pixel-peep around the lettering (top-left quadrant)
        strip(items, OUT / f"{name}_crop.png", crop=(int(w * 0.02), int(h * 0.22), int(w * 0.52), int(h * 0.72)))
    return rows


def main():
    bench(letterform_board(), "letterform_sign")
    bench(sticker_board(), "sticker")
    bench(photo_like(), "photo_proxy")
    print("\nsmaller edge_px + smaller halo% = lettering a customer will read as 'ชัด'.")


if __name__ == "__main__":
    main()
