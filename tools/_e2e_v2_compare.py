"""Head-to-head: the ONNX model set found in assets/models V2 vs our shipped .pth set.

Same input crop, same output resolution, same metric as tools/_e2e_sharpness.py
(Laplacian variance = edge energy, compared against plain Lanczos at the same
size so "bigger but not sharper" cannot win).

Run with onnxruntime on PYTHONPATH (kept out of the project venv):

  PYTHONPATH=/c/Users/CRXZY/.cache/onnxbench \
    .venv/Scripts/python.exe tools/_e2e_v2_compare.py
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, ".")

import cv2
import numpy as np

from app.ai_engine.engine import ModelRunner, cv2_resize_to

SRC = "build/_e2e_face/face.jpg"
V2 = Path("assets/models V2")
OUT_DIR = Path("build/_e2e_face")
CROP = 320  # source pixels fed to every model

# key -> catalog key; the ONNX twins come from models V2
OUR_MODELS = [
    ("realesr-general-x4v3", "realesr-general-x4v3"),
    ("realesrnet-x4plus", "realesrnet-x4plus"),
    ("esrgan-srx4-df2k", "esrgan-srx4-df2k"),
    ("swinir-realsr-x4", "swinir-realsr-x4"),
    ("nomos8k-dat-x4", "nomos8k-dat-x4"),
]

V2_MODELS = [
    ("v2 realesr-general-x4v3.onnx", V2 / "realesrgan/photo/realesr-general-x4v3.onnx"),
    ("v2 swin_unet scale4x", V2 / "swin_unet/photo/scale4x.onnx"),
    ("v2 swin_unet noise0_scale4x", V2 / "swin_unet/photo/noise0_scale4x.onnx"),
    ("v2 swin_unet noise2_scale4x", V2 / "swin_unet/photo/noise2_scale4x.onnx"),
    ("v2 swin_unet noise3_scale4x", V2 / "swin_unet/photo/noise3_scale4x.onnx"),
    ("v2 swin_unet noise0 (2x?)", V2 / "swin_unet/photo/noise0.onnx"),
    ("v2 swin_unet scale2x", V2 / "swin_unet/photo/scale2x.onnx"),
]


def sharp(img: np.ndarray) -> float:
    g = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY) if img.ndim == 3 else img
    return float(cv2.Laplacian(g, cv2.CV_64F).var())


def load_crop() -> np.ndarray:
    bgr = cv2.imread(SRC)
    if bgr is None:
        raise SystemExit(f"missing {SRC}")
    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
    h, w = rgb.shape[:2]
    y0 = max(0, h // 2 - CROP // 2)
    x0 = max(0, w // 2 - CROP // 2)
    crop = rgb[y0:y0 + CROP, x0:x0 + CROP]
    return np.ascontiguousarray(crop)


def run_onnx(path: Path, src: np.ndarray) -> tuple[np.ndarray, float]:
    import onnxruntime as ort

    so = ort.SessionOptions()
    so.log_severity_level = 3
    so.intra_op_num_threads = 0
    sess = ort.InferenceSession(str(path), so, providers=["CPUExecutionProvider"])
    name = sess.get_inputs()[0].name
    x = src.astype(np.float32)[None].transpose(0, 3, 1, 2) / 255.0
    t0 = time.perf_counter()
    y = sess.run(None, {name: x})[0]
    dt = time.perf_counter() - t0
    y = np.clip(y[0].transpose(1, 2, 0), 0.0, 1.0)
    return (y * 255.0 + 0.5).astype(np.uint8), dt


def main() -> int:
    src = load_crop()
    h, w = src.shape[:2]
    print(f"source crop {w}x{h}  ({SRC})")

    # baseline: plain Lanczos at the 4x size
    base4 = cv2_resize_to(src, w * 4, h * 4)
    base_sharp = sharp(base4)
    print(f"\nbaseline  Lanczos 4x  {base4.shape[1]}x{base4.shape[0]}  "
          f"laplacian {base_sharp:8.1f}   1.00x\n")

    rows: list[tuple] = []
    tiles: dict[str, np.ndarray] = {}

    from app.model_manager.manager import ModelManager


    mgr = ModelManager(Path("assets/models"))
    for label, key in OUR_MODELS:
        if not mgr.is_installed(key):
            print(f"skip {label}: not installed")
            continue
        try:
            runner = ModelRunner(mgr, key, "cuda:0", half=True)
            t0 = time.perf_counter()
            out = runner(src)
            dt = time.perf_counter() - t0
            sc = out.shape[1] / w
            out4 = out if abs(sc - 4.0) < 0.01 else cv2_resize_to(out, w * 4, h * 4)
            s = sharp(out4)
            rows.append((f"{label} [torch/cuda]", sc, dt, s, s / base_sharp))
            tiles[f"our_{key}"] = out4
            print(f"ours   {label:28s} {out.shape[1]}x{out.shape[0]} "
                  f"{dt:6.1f}s  laplacian {s:8.1f}  {s / base_sharp:5.2f}x")
            del runner
        except Exception as e:
            print(f"ours   {label}: FAILED {type(e).__name__}: {e}")

    have_ort = True
    try:
        import onnxruntime  # noqa: F401
    except Exception as e:
        print(f"\nonnxruntime unavailable: {e}")
        have_ort = False

    if have_ort:
        for label, path in V2_MODELS:
            if not path.exists():
                print(f"skip {label}: missing file")
                continue
            try:
                out, dt = run_onnx(path, src)
                sc = out.shape[1] / w
                out4 = out if abs(sc - 4.0) < 0.01 else cv2_resize_to(out, w * 4, h * 4)
                s = sharp(out4)
                rows.append((f"{label} [onnx/cpu]", sc, dt, s, s / base_sharp))
                tiles[label.split()[1]] = out4
                print(f"v2     {label:28s} {out.shape[1]}x{out.shape[0]} "
                      f"{dt:6.1f}s  laplacian {s:8.1f}  {s / base_sharp:5.2f}x")
            except Exception as e:
                print(f"v2     {label}: FAILED {type(e).__name__}: {e}")

    # side-by-side crops so the user can judge with their own eyes
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    zoom = (w * 4) // 2  # half of the 4x image, i.e. a 2x pixel-peep window
    picks = [("lanczos", base4)] + list(tiles.items())
    cols = []
    for name, img in picks:
        if img.shape[:2] != base4.shape[:2]:
            img = cv2_resize_to(img, base4.shape[1], base4.shape[0])
        cy, cx = img.shape[0] // 2, img.shape[1] // 2
        window = img[cy - zoom // 2:cy + zoom // 2, cx - zoom // 2:cx + zoom // 2]
        cols.append((name, cv2.cvtColor(window, cv2.COLOR_RGB2BGR)))
    row_h = max(im.shape[0] for _, im in cols)
    for i in range(0, len(cols), 4):
        chunk = cols[i:i + 4]
        strip = np.hstack([
            cv2.copyMakeBorder(im, 28, 4, 4, 4, cv2.BORDER_CONSTANT, value=(20, 20, 20))
            for _, im in chunk
        ])
        for j, (name, _) in enumerate(chunk):
            cv2.putText(strip, name[:26], (10 + j * (zoom + 8), 19),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1, cv2.LINE_AA)
        dst = OUT_DIR / f"v2_compare_{i // 4}.png"
        cv2.imwrite(str(dst), strip)
        print(f"wrote {dst}  ({strip.shape[1]}x{strip.shape[0]})")

    print("\n--- ranking at identical 4x output size (sharpness vs plain Lanczos) ---")
    for label, sc, dt, s, ratio in sorted(rows, key=lambda r: -r[4]):
        print(f"{ratio:5.2f}x  {s:8.1f}  {dt:6.1f}s  scale {sc:.0f}x  {label}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
