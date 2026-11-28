"""Is a light 4x model worth adding for weak machines?

Compares, on the SAME crop and the SAME 4x output size:
  - what we ship today (x4v3 default, and the sharp tier),
  - the V2 ONNX swin_unet set's best 4x model,
  - a license-clean SPAN candidate (4xNomosUni_span_multijpg, CC-BY-4.0).

Reports sharpness vs plain Lanczos, wall time on CUDA and on CPU, and how each
survives a JPEG-degraded source (what customers actually send from a phone).
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, ".")

import cv2
import numpy as np

from app.ai_engine.engine import ModelRunner, cv2_resize_to
from app.model_manager.manager import ModelManager

V2 = Path("assets/models V2")
OUT = Path("build/_e2e_face")


def sharp(img: np.ndarray) -> float:
    g = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY) if img.ndim == 3 else img
    return float(cv2.Laplacian(g, cv2.CV_64F).var())


def crop_of(src_path: str, size: int) -> np.ndarray:
    bgr = cv2.imread(src_path)
    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
    h, w = rgb.shape[:2]
    y0, x0 = max(0, h // 2 - size // 2), max(0, w // 2 - size // 2)
    return np.ascontiguousarray(rgb[y0:y0 + size, x0:x0 + size])


def degrade(src: np.ndarray, q: int, factor: int = 4) -> np.ndarray:
    h, w = src.shape[:2]
    small = cv2.resize(src, (w // factor, h // factor), interpolation=cv2.INTER_AREA)
    ok, enc = cv2.imencode(".jpg", cv2.cvtColor(small, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, q])
    return cv2.cvtColor(cv2.imdecode(enc, cv2.IMREAD_COLOR), cv2.COLOR_BGR2RGB) if ok else small


def run_onnx(path: Path, src: np.ndarray):
    import onnxruntime as ort

    so = ort.SessionOptions()
    so.log_severity_level = 3
    sess = ort.InferenceSession(str(path), so, providers=["CPUExecutionProvider"])
    name = sess.get_inputs()[0].name
    x = src.astype(np.float32)[None].transpose(0, 3, 1, 2) / 255.0
    t0 = time.perf_counter()
    y = sess.run(None, {name: x})[0]
    dt = time.perf_counter() - t0
    y = np.clip(y[0].transpose(1, 2, 0), 0, 1)
    return (y * 255 + 0.5).astype(np.uint8), dt


def bench(src: np.ndarray, tag: str, q: int) -> None:
    h, w = src.shape[:2]
    base = cv2_resize_to(src, w * 4, h * 4)
    b_sharp = sharp(base)
    print(f"\n=== {tag}  ({w}x{h} source, jpeg q{q})  baseline lanczos {b_sharp:.1f}")
    rows = []

    mgr = ModelManager(Path("assets/models"))
    for key in ("realesr-general-x4v3", "nomos8k-dat-x4", "4xnomosuni-span"):
        if not mgr.is_installed(key):
            print(f"  skip {key} (not installed)")
            continue
        for dev in ("cuda:0", "cpu"):
            try:
                r = ModelRunner(mgr, key, dev, half=(dev != "cpu"))
                t0 = time.perf_counter()
                out = r(src)
                dt = time.perf_counter() - t0
                out = cv2_resize_to(out, w * 4, h * 4)
                s = sharp(out)
                rows.append((key, dev, dt, s, s / b_sharp))
                print(f"  ours {key:22s} {dev:6s} {dt:7.2f}s  laplacian {s:8.1f}  {s/b_sharp:5.2f}x")
                del r
            except Exception as e:
                print(f"  ours {key:22s} {dev:6s} FAILED {type(e).__name__}: {str(e)[:70]}")

    p = V2 / "swin_unet/photo/noise0_scale4x.onnx"
    if p.exists():
        padded = cv2.copyMakeBorder(src, 8, 8, 8, 8, cv2.BORDER_REFLECT_101)
        ph, pw = (-padded.shape[0]) % 16, (-padded.shape[1]) % 16
        padded = cv2.copyMakeBorder(padded, 0, ph, 0, pw, cv2.BORDER_REFLECT_101)
        out, dt = run_onnx(p, padded)
        out = out[32:32 + h * 4, 32:32 + w * 4]
        out = cv2_resize_to(out, w * 4, h * 4)
        s = sharp(out)
        rows.append(("v2 swin_unet", "cpu", dt, s, s / b_sharp))
        print(f"  v2   swin_unet noise0        cpu    {dt:7.2f}s  laplacian {s:8.1f}  {s/b_sharp:5.2f}x")

    print("  --- ranked ---")
    for key, dev, dt, s, ratio in sorted(rows, key=lambda r: -r[4]):
        print(f"  {ratio:5.2f}x  {s:8.1f}  {dt:7.2f}s  {dev:6s}  {key}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default="build/_e2e_face/face.jpg")
    ap.add_argument("--size", type=int, default=320)
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    big = crop_of(args.src, args.size)
    bench(big, "clean source", 95)
    bench(degrade(big, 40), "phone jpeg q40 (customer file)", 40)
