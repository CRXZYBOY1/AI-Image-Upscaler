"""Reproduce the customer's exact comparison: zoom into the upscaled result
and compare with the original — same field of view, same screen size.

Variants tested:
  1. current defaults (ai_strength 0.6, sharpen 0.35, denoise 0.12)
  2. ai_strength = 1.0 (pure AI output, no blend with the plain upscale)
  3. same + TTA 4 (averaging augments — smoother, more accurate)
  4. sharp model (Nomos8k DAT, the optional heavy download)

Metric: Laplacian variance of the result rescaled back to the ORIGINAL size,
compared against the original itself. >= 1.0 means we did not lose sharpness
relative to the source; > 1.0 means we genuinely added crispness.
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

SRC = "build/_e2e_face/face.jpg"
bgr = cv2.imread(SRC)
rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
H, W = rgb.shape[:2]
FACTOR = 2.0
mgr = ModelManager(Settings().model_dir())


def sharp(img):
    g = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)
    return float(cv2.Laplacian(g, cv2.CV_64F).var())


def roundtrip_score(out):
    """Rescale the 2x result back to original size; compare with the original."""
    back = cv2.resize(out, (W, H), interpolation=cv2.INTER_AREA)
    return sharp(back) / sharp(rgb)


base_sharp = sharp(rgb)
print(f"original sharpness (baseline): {base_sharp:.1f}")
print()

cases = [
    ("defaults (strength 0.6)", dict(factor=FACTOR, mode=Mode.BALANCED, model_key="realesr-general-x4v3",
                                     ai_strength=0.6, tile_size=256,
                                     enhance=EnhanceParams(sharpen=0.35, denoise=0.12, edge_enhance=0.25))),
    ("strength 1.0 (no blend)", dict(factor=FACTOR, mode=Mode.BALANCED, model_key="realesr-general-x4v3",
                                     ai_strength=1.0, tile_size=256,
                                     enhance=EnhanceParams(sharpen=0.35, denoise=0.12, edge_enhance=0.25))),
    ("strength 1.0 + TTA4", dict(factor=FACTOR, mode=Mode.BALANCED, model_key="realesr-general-x4v3",
                                 ai_strength=1.0, tta=4, tile_size=256,
                                 enhance=EnhanceParams(sharpen=0.35, denoise=0.12, edge_enhance=0.25))),
]

for label, kw in cases:
    out, st = upscale(rgb.copy(), UpscaleRequest(**kw), mgr)
    rt = roundtrip_score(out)
    print(f"{label:28s} roundtrip sharpness = {rt:.2f}x original  ({st.seconds:.1f}s)")

# the heavy sharp model, if it happens to be on this machine
from app.model_manager.manager import BY_KEY

if mgr.is_installed("nomos8k-dat-x4"):
    out, st = upscale(rgb.copy(), UpscaleRequest(
        factor=FACTOR, mode=Mode.BALANCED, model_key="nomos8k-dat-x4", ai_strength=1.0, tile_size=256,
        enhance=EnhanceParams(sharpen=0.35, denoise=0.12, edge_enhance=0.25)), mgr)
    print(f"{'Nomos8k DAT (sharp model)':28s} roundtrip sharpness = {roundtrip_score(out):.2f}x original  ({st.seconds:.1f}s)")
