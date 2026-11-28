"""Visual proof for the SPAN tier: eyeball it, do not trust Laplacian alone.

Row 1: a phone-JPEG customer file (q40) at 4x - lanczos / x4v3 / SPAN / DAT.
Row 2: the vinyl-sign board - does SPAN keep letterforms clean enough to print?
Writes build/_e2e_face/span_jpeg.png and span_sign.png
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, ".")

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from app.ai_engine.engine import ModelRunner, cv2_resize_to
from app.model_manager.manager import ModelManager

OUT = Path("build/_e2e_face")
FONT = "assets/fonts/LINESeedSansTH_Bd.ttf"


def sharp(img):
    g = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY) if img.ndim == 3 else img
    return float(cv2.Laplacian(g, cv2.CV_64F).var())


def strip(items, path, note=""):
    h = max(im.shape[0] for _, im in items)
    tiles = []
    for name, im in items:
        if im.shape[0] != h:
            s = h / im.shape[0]
            im = cv2_resize_to(im, int(round(im.shape[1] * s)), h)
        tiles.append(cv2.copyMakeBorder(cv2.cvtColor(im, cv2.COLOR_RGB2BGR), 26, 4, 4, 4,
                                        cv2.BORDER_CONSTANT, value=(24, 24, 24)))
    out = np.hstack(tiles)
    x = 10
    for name, _ in items:
        cv2.putText(out, name[:34], (x, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1, cv2.LINE_AA)
        x += tiles[0].shape[1]
    cv2.imwrite(str(path), out)
    print(f"wrote {path}  ({out.shape[1]}x{out.shape[0]}) {note}")


def window(img: np.ndarray, cy: int, cx: int, size: int) -> np.ndarray:
    """Clamped square crop — never runs off the edge (a negative slice start
    silently returns a 10-pixel sliver instead of failing)."""
    h, w = img.shape[:2]
    size = max(16, min(size, h, w))
    y0 = max(0, min(h - size, cy - size // 2))
    x0 = max(0, min(w - size, cx - size // 2))
    return img[y0:y0 + size, x0:x0 + size]


def jpeg_row(size=110, q=40):
    bgr = cv2.imread("build/_e2e_face/face.jpg")
    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
    h, w = rgb.shape[:2]
    y0, x0 = h // 2 - 220, w // 2 - 160
    big = rgb[y0:y0 + 440, x0:x0 + 320]
    small = cv2.resize(big, (320 // 4, 440 // 4), interpolation=cv2.INTER_AREA)
    ok, enc = cv2.imencode(".jpg", cv2.cvtColor(small, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, q])
    src = cv2.cvtColor(cv2.imdecode(enc, cv2.IMREAD_COLOR), cv2.COLOR_BGR2RGB)

    base = cv2_resize_to(src, src.shape[1] * 4, src.shape[0] * 4)
    items = [("Lanczos 4x", base)]
    mgr = ModelManager(Path("assets/models"))
    for key, label in (("realesr-general-x4v3", "ours x4v3"), ("4xnomosuni-span", "ours SPAN 4MB"),
                       ("nomos8k-dat-x4", "ours DAT 295MB")):
        r = ModelRunner(mgr, key, "cuda:0", half=True)
        out = r(src)
        out = cv2_resize_to(out, base.shape[1], base.shape[0])
        items.append((f"{label}  {sharp(out)/sharp(base):.1f}x", out))
        print(f"  {label:16s} laplacian {sharp(out):8.1f}  {sharp(out)/sharp(base):5.2f}x lanczos")
        del r
    cy, cx = base.shape[0] // 2, base.shape[1] // 2
    crop = [(n, window(im, cy, cx, 460)) for n, im in items]
    strip(crop, OUT / "span_jpeg.png", "phone jpeg q40, 100% crop")


def sign_row():
    w, h = 900, 320
    img = Image.new("RGB", (w, h), (18, 92, 170))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, w, 42], fill=(250, 205, 20))
    d.text((40, 110), "ป้ายไวนิล", font=ImageFont.truetype(FONT, 96), fill=(255, 255, 255))
    d.text((44, 225), "โทร 08X-XXX-XXXX  สติ๊กเกอร์", font=ImageFont.truetype(FONT, 40), fill=(250, 205, 20))
    full = np.array(img)
    small = cv2.resize(full, (w // 4, h // 4), interpolation=cv2.INTER_AREA)
    small = cv2.GaussianBlur(small, (3, 3), 0.6)
    ok, enc = cv2.imencode(".jpg", cv2.cvtColor(small, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, 72])
    src = cv2.cvtColor(cv2.imdecode(enc, cv2.IMREAD_COLOR), cv2.COLOR_BGR2RGB)

    base = cv2_resize_to(src, src.shape[1] * 4, src.shape[0] * 4)
    items = [("Lanczos 4x", base)]
    mgr = ModelManager(Path("assets/models"))
    for key, label in (("realesrnet-x4plus", "ours realesrnet (งานพิมพ์)"),
                       ("4xnomosuni-span", "ours SPAN 4MB")):
        r = ModelRunner(mgr, key, "cuda:0", half=True)
        out = cv2_resize_to(r(src), base.shape[1], base.shape[0])
        items.append((f"{label}  {sharp(out)/sharp(base):.1f}x", out))
        print(f"  {label:26s} laplacian {sharp(out):8.1f}  {sharp(out)/sharp(base):5.2f}x lanczos")
        del r
    cy, cx = int(base.shape[0] * 0.55), int(base.shape[1] * 0.25)
    crop = [(n, window(im, cy, cx, 360)) for n, im in items]
    strip(crop, OUT / "span_sign.png", "vinyl sign letterforms, 100% crop")


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    print("--- phone jpeg ---")
    jpeg_row()
    print("--- sign ---")
    sign_row()
