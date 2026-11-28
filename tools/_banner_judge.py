"""One-off judge: is the exported banner (user's real customer file) sharp
enough to print at 30x15 cm? Saves native + zoomed crops for visual review."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

SRC = Path(r"C:\Users\CRXZY\Downloads\แบนเนอร์ประชุมผู้ปกครองสีสันสดใสๅ_30x15cm_150dpi.tiff")
OUT = Path(r"C:\Users\CRXZY\Desktop\AI Image Upscaler\build\_banner_inspect")
OUT.mkdir(parents=True, exist_ok=True)

from PIL import Image
import cv2

im = Image.open(SRC)
meta = {
    "size": im.size,
    "mode": im.mode,
    "dpi": im.info.get("dpi"),
    "compression": im.info.get("compression"),
    "has_icc": bool(im.info.get("icc_profile")),
}

if im.mode != "RGB":
    rgb = np.asarray(im.convert("RGB"))
else:
    rgb = np.asarray(im)

h, w = rgb.shape[:2]
g = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY).astype(np.float32)


def grid_ratio(gray):
    """JPEG 8px-grid discontinuity ratio at native res."""
    dv = np.abs(np.diff(gray.astype(np.float32), axis=0)).mean(axis=1)
    dh = np.abs(np.diff(gray.astype(np.float32), axis=1)).mean(axis=0)
    r1 = dv[7::8].mean() / (dv.mean() + 1e-6)
    r2 = dh[7::8].mean() / (dh.mean() + 1e-6)
    return round(float(max(r1, r2)), 2)


report = {
    "meta": {k: str(v) for k, v in meta.items()},
    "pixels": [w, h],
    "effective_dpi_at_30cm_width": round(w / (30 / 2.54), 1),
    "effective_dpi_at_15cm_height": round(h / (15 / 2.54), 1),
    "laplacian_var_sharpness": round(float(cv2.Laplacian(g, cv2.CV_32F).var()), 1),
    "jpeg_grid_ratio": grid_ratio(g),
    "unique_colors": int(len(np.unique(rgb.reshape(-1, rgb.shape[2]), axis=0))),
}

# full-image view for the panel
vw = 1400
vh = max(1, int(h * vw / w))
Image.fromarray(rgb).resize((vw, vh), Image.LANCZOS).save(OUT / "full_view.png")

# busiest tiles -> native + 3x nearest crops (edge inspection)
tile = 256
scores = []
for y in range(0, h - tile + 1, tile):
    for x in range(0, w - tile + 1, tile):
        t = g[y:y + tile, x:x + tile]
        scores.append((float(cv2.Laplacian(t, cv2.CV_32F).var()), x, y))
scores.sort(reverse=True)

crops = []
for i, (s, x, y) in enumerate(scores[:6]):
    c = rgb[y:y + tile, x:x + tile]
    Image.fromarray(c).save(OUT / f"crop{i}_native_{x}_{y}.png")
    z = np.kron(c, np.ones((3, 3, 1), dtype=np.uint8))
    Image.fromarray(z).save(OUT / f"crop{i}_zoom3_{x}_{y}.png")
    crops.append({"lap_var": round(s, 1), "xy": [x, y]})
report["busiest_crops"] = crops

print(json.dumps(report, indent=2, ensure_ascii=False))
