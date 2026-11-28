"""Does the pipeline actually add sharpness, or just resize?

Measures Laplacian variance (edge energy) at the SAME output resolution:
  A) plain Lanczos upscale (what "just resizing" gives)
  B) our pipeline with the default photo preset
  C) our pipeline with sharpen at max
If B/C > A, the AI genuinely adds detail beyond a resize.
"""
import sys

sys.path.insert(0, ".")

import cv2
import numpy as np

from app.ai_engine.engine import Mode, UpscaleRequest
from app.ai_engine.pipeline import upscale
from app.core.settings import Settings
from app.image_processing.enhance import EnhanceParams
from app.model_manager.manager import ModelManager
from app.core.presets import PRESETS

SRC = "build/_e2e_face/face.jpg"
bgr = cv2.imread(SRC)
rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)

FACTOR = 2.0
H, W = rgb.shape[:2]
OH, OW = int(H * FACTOR), int(W * FACTOR)


def sharp(img):
    g = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)
    return float(cv2.Laplacian(g, cv2.CV_64F).var())


# A) plain resize — "just bigger, no sharper"
plain = cv2.resize(rgb, (OW, OH), interpolation=cv2.INTER_LANCZOS4)

photo = next(p for p in PRESETS if p.key == "photo")
mgr = ModelManager(Settings().model_dir())

# B) default photo preset (model auto + enhance params from preset)
out_b, st_b = upscale(
    rgb.copy(),
    UpscaleRequest(factor=FACTOR, mode=photo.mode, model_key="realesr-general-x4v3",
                   tile_size=256, enhance=EnhanceParams(
                       sharpen=photo.sharpen, denoise=photo.denoise, deblur=photo.deblur,
                       edge_enhance=photo.edge_enhance, chroma_denoise=photo.chroma_denoise,
                       jpeg_fix=photo.jpeg_fix, skin_protect=photo.skin_protect)),
    mgr,
)

# C) sharpening cranked
out_c, st_c = upscale(
    rgb.copy(),
    UpscaleRequest(factor=FACTOR, mode=Mode.BALANCED, model_key="realesr-general-x4v3",
                   tile_size=256, enhance=EnhanceParams(sharpen=0.8, denoise=0.1, deblur=0.3, edge_enhance=0.5)),
    mgr,
)

print(f"source {W}x{H} -> {OW}x{OH}")
print(f"model used: {st_b.model_used}   device: {st_b.device_used}")
print()
print("sharpness (Laplacian variance, same output size):")
print(f"  A  plain Lanczos resize      : {sharp(plain):10.1f}   (baseline = 'just resize')")
print(f"  B  our default photo preset  : {sharp(out_b):10.1f}   ({sharp(out_b)/sharp(plain):.2f}x vs A)")
print(f"  C  our pipeline sharpen 0.8  : {sharp(out_c):10.1f}   ({sharp(out_c)/sharp(plain):.2f}x vs A)")
print()
print("per-channel high-frequency energy (detail the AI invented):")


def hf(img):
    g = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)
    lap = cv2.Laplacian(g, cv2.CV_32F)
    return float(np.abs(lap).mean())


print(f"  A plain : {hf(plain):.3f}   B default: {hf(out_b):.3f}   C sharp: {hf(out_c):.3f}")

cv2.imwrite("build/_e2e_face/sharp_A_plain.png", cv2.cvtColor(plain, cv2.COLOR_RGB2BGR))
cv2.imwrite("build/_e2e_face/sharp_B_default.png", cv2.cvtColor(out_b, cv2.COLOR_RGB2BGR))
cv2.imwrite("build/_e2e_face/sharp_C_max.png", cv2.cvtColor(out_c, cv2.COLOR_RGB2BGR))
