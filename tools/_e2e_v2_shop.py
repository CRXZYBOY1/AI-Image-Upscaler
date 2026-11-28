"""Two shop-relevant A/B tests against the assets/models V2 ONNX set.

1. Letterforms: a synthetic vinyl-sign board (Thai text + logo bars), degraded
   to a low-res customer file, then 4x with our print-safe model vs the best
   V2 swin_unet. Signs live or die on letterforms, not on edge energy.
2. Faces: the same 512 crop through our CodeFormer and through the V2
   GFPGAN 1.4 ONNX, so the two face restorers can be judged side by side.

Writes PNGs to build/_e2e_face/ for eyeballing.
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

OUT = Path("build/_e2e_face")
V2 = Path("assets/models V2")
FONT = "assets/fonts/LINESeedSansTH_Bd.ttf"


def sharp(img: np.ndarray) -> float:
    g = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY) if img.ndim == 3 else img
    return float(cv2.Laplacian(g, cv2.CV_64F).var())


def make_sign(w: int = 900, h: int = 320) -> np.ndarray:
    """A flat-colour shop board: Thai lettering plus a logo-ish mark."""
    img = Image.new("RGB", (w, h), (18, 92, 170))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, w, 42], fill=(250, 205, 20))
    d.ellipse([w - 150, 70, w - 40, 180], fill=(250, 205, 20))
    d.polygon([(w - 110, 100), (w - 60, 160), (w - 130, 160)], fill=(18, 92, 170))
    f_big = ImageFont.truetype(FONT, 96)
    f_small = ImageFont.truetype(FONT, 40)
    d.text((40, 110), "ป้ายไวนิล", font=f_big, fill=(255, 255, 255))
    d.text((44, 225), "โทร 08X-XXX-XXXX  สติ๊กเกอร์", font=f_small, fill=(250, 205, 20))
    d.text((500, -4), "CZ-UPSCALER", font=f_small, fill=(18, 92, 170))
    return np.array(img)


def degrade(img: np.ndarray, factor: int = 4) -> np.ndarray:
    """What a customer actually sends: the banner photoed/saved far too small."""
    h, w = img.shape[:2]
    small = cv2.resize(img, (w // factor, h // factor), interpolation=cv2.INTER_AREA)
    # a little sensor/JPEG softness so it is not a clean synthetic downscale
    small = cv2.GaussianBlur(small, (3, 3), 0.6)
    ok, enc = cv2.imencode(".jpg", cv2.cvtColor(small, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, 72])
    return cv2.cvtColor(cv2.imdecode(enc, cv2.IMREAD_COLOR), cv2.COLOR_BGR2RGB) if ok else small


def run_onnx(path: Path, src: np.ndarray) -> tuple[np.ndarray, float]:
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


def strip(items: list[tuple[str, np.ndarray]], path: Path, title: str) -> None:
    h = max(im.shape[0] for _, im in items)
    tiles = []
    for name, im in items:
        if im.shape[0] != h:
            s = h / im.shape[0]
            im = cv2_resize_to(im, int(round(im.shape[1] * s)), h)
        bgr = cv2.cvtColor(im, cv2.COLOR_RGB2BGR)
        tiles.append(cv2.copyMakeBorder(bgr, 26, 4, 4, 4, cv2.BORDER_CONSTANT, value=(24, 24, 24)))
    strip_img = np.hstack(tiles)
    x = 10
    for name, im in items:
        cv2.putText(strip_img, name[:30], (x, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1, cv2.LINE_AA)
        x += im.shape[1] + 8
    cv2.imwrite(str(path), strip_img)
    print(f"wrote {path} ({strip_img.shape[1]}x{strip_img.shape[0]})  [{title}]")


def sign_test() -> None:
    from app.model_manager.manager import ModelManager

    print("\n=== 1. letterforms (vinyl sign) ===")
    full = make_sign()
    src = degrade(full, 4)
    print(f"customer file: {src.shape[1]}x{src.shape[0]}  ->  target {src.shape[1]*4}x{src.shape[0]*4}")

    base = cv2_resize_to(src, src.shape[1] * 4, src.shape[0] * 4)
    items = [("Lanczos 4x (no AI)", base)]

    mgr = ModelManager(Path("assets/models"))
    for key in ("realesrnet-x4plus", "realesr-general-x4v3"):
        if mgr.is_installed(key):
            r = ModelRunner(mgr, key, "cuda:0", half=True)
            t0 = time.perf_counter()
            out = r(src)
            dt = time.perf_counter() - t0
            out = cv2_resize_to(out, base.shape[1], base.shape[0])
            items.append((f"ours {key[:18]}", out))
            print(f"  ours {key:22s} {dt:5.1f}s  laplacian {sharp(out):7.1f}  ({sharp(out)/sharp(base):4.2f}x lanczos)")
            del r

    for label in ("noise0_scale4x", "noise2_scale4x"):
        p = V2 / "swin_unet/photo" / f"{label}.onnx"
        try:
            # These graphs take no arbitrary size: the U-Net skip connections
            # need every axis to be a multiple of 16, otherwise onnxruntime dies
            # with "Attempting to broadcast an axis by a dimension other than 1".
            # They also crop 8 source px off each side, which is what the set's
            # own utils/reflection_pad.onnx exists to compensate. Correct usage:
            # reflect-pad 8 px, pad to /16, run, then cut 8*scale px back off.
            h0, w0 = src.shape[:2]
            padded = cv2.copyMakeBorder(src, 8, 8, 8, 8, cv2.BORDER_REFLECT_101)
            ph, pw = (-padded.shape[0]) % 16, (-padded.shape[1]) % 16
            padded = cv2.copyMakeBorder(padded, 0, ph, 0, pw, cv2.BORDER_REFLECT_101)
            out, dt = run_onnx(p, padded)
            c = 8 * 4  # model scale
            out = out[c:c + h0 * 4, c:c + w0 * 4]
            out = cv2_resize_to(out, base.shape[1], base.shape[0])
            items.append((f"v2 swin_unet {label[6:]}", out))
            print(f"  v2   swin_unet {label:16s} {dt:5.1f}s  laplacian {sharp(out):7.1f}  ({sharp(out)/sharp(base):4.2f}x lanczos)")
        except Exception as e:
            print(f"  v2   {label}: FAILED {type(e).__name__}: {str(e)[:90]}")

    strip(items, OUT / "v2_sign_compare.png", "full board")
    # pixel-peep: a 200px-wide window around the lettering
    h, w = base.shape[:2]
    cy, cx = int(h * 0.55), int(w * 0.25)
    win = 320
    crop_items = [
        (n, im[max(0, cy - win // 2):cy + win // 2, max(0, cx - win // 2):cx + win // 2])
        for n, im in items
    ]
    strip(crop_items, OUT / "v2_sign_zoom.png", "lettering zoom")


def face_test() -> None:
    print("\n=== 2. face restoration ===")
    from app.ai_engine.face_restore import detect_faces_yunet, restore_face_patch

    bgr = cv2.imread("build/_e2e_face/face.jpg")
    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
    faces = detect_faces_yunet(rgb)
    print(f"faces detected: {len(faces)}")
    if not faces:
        return
    x, y, fw, fh = max(faces, key=lambda f: f[2] * f[3])
    pad = int(0.35 * max(fw, fh))
    x0, y0 = max(0, x - pad), max(0, y - pad)
    x1, y1 = min(rgb.shape[1], x + fw + pad), min(rgb.shape[0], y + fh + pad)
    crop = rgb[y0:y1, x0:x1]
    sq = max(crop.shape[:2])  # square it, then feed 512 as every face net expects
    canvas = np.zeros((sq, sq, 3), np.uint8)
    canvas[:crop.shape[0], :crop.shape[1]] = crop
    face512 = cv2_resize_to(canvas, 512, 512)

    # faint JPEG degradation so restoration has something to fix
    ok, enc = cv2.imencode(".jpg", cv2.cvtColor(face512, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, 60])
    face512 = cv2.cvtColor(cv2.imdecode(enc, cv2.IMREAD_COLOR), cv2.COLOR_BGR2RGB)

    items = [("input (degraded 512)", face512)]

    t0 = time.perf_counter()
    ours = restore_face_patch(face512, fidelity=0.7, device="cuda:0")
    dt = time.perf_counter() - t0
    items.append(("ours CodeFormer", ours))
    print(f"  ours CodeFormer   {dt:5.1f}s  laplacian {sharp(ours):7.1f}")

    p = V2 / "face/gfpgan_1.4.onnx"
    if p.exists():
        try:
            out, dt = run_onnx(p, face512)
            items.append(("v2 GFPGAN 1.4", out))
            print(f"  v2   GFPGAN 1.4   {dt:5.1f}s  laplacian {sharp(out):7.1f}")
        except Exception as e:
            print(f"  v2 GFPGAN FAILED: {type(e).__name__}: {e}")

    half = [("lanczos", cv2_resize_to(face512, 256, 256))]
    for name, im in items[1:]:
        half.append((name, cv2_resize_to(im, 256, 256)))
    strip([('input 512 -> 256', cv2_resize_to(face512, 256, 256)), *half[1:], ('input 512 -> 256 ', cv2_resize_to(face512, 256, 256))][:3],
          OUT / "v2_face_compare.png", "face 512 native")
    strip([(n, cv2_resize_to(im, 512, 512)) for n, im in items], OUT / "v2_face_full.png", "face full")


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    sign_test()
    face_test()
