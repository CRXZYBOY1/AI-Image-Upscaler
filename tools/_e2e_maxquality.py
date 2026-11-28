"""Measure the MAX_QUALITY upgrade: deconvolution + multiscale sharpen +
sharpest installed model, against the old behaviour."""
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
rgb = cv2.cvtColor(cv2.imread(SRC), cv2.COLOR_BGR2RGB)
H, W = rgb.shape[:2]
FACTOR = 2.0
mgr = ModelManager(Settings().model_dir())

base_sharp = float(cv2.Laplacian(cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY), cv2.CV_64F).var())
print(f"original sharpness baseline: {base_sharp:.1f}")


def rt(out):
    back = cv2.resize(out, (W, H), interpolation=cv2.INTER_AREA)
    return float(cv2.Laplacian(cv2.cvtColor(back, cv2.COLOR_RGB2GRAY), cv2.CV_64F).var()) / base_sharp


def zoom_metric(out):
    """What the customer sees: same field of view, result displayed at half scale."""
    return float(cv2.Laplacian(
        cv2.cvtColor(cv2.resize(out, (W, H), interpolation=cv2.INTER_AREA), cv2.COLOR_RGB2GRAY),
        cv2.CV_64F).var())


cases = []
# old behaviour: general model + blend 0.6 + old edge_aware 0.35
cases.append(("OLD: general + 0.6 + edge0.35", dict(
    factor=FACTOR, mode=Mode.BALANCED, model_key="realesr-general-x4v3", ai_strength=0.6,
    tile_size=256, enhance=EnhanceParams(sharpen=0.2, denoise=0.25))))
# new: general model, strength 1.0, tuned enhance
cases.append(("NEW: general + 1.0 + sharpen0.35", dict(
    factor=FACTOR, mode=Mode.BALANCED, model_key="realesr-general-x4v3", ai_strength=1.0,
    tile_size=256, enhance=EnhanceParams(sharpen=0.35, denoise=0.12, edge_enhance=0.25))))
# new MAX_QUALITY: deconvolution + multiscale, strength forced to 1.0
cases.append(("NEW: MAX_QUALITY (deconv+multi)", dict(
    factor=FACTOR, mode=Mode.MAX_QUALITY, model_key="realesr-general-x4v3", ai_strength=1.0,
    tile_size=256, enhance=EnhanceParams(sharpen=0.35, denoise=0.12, edge_enhance=0.25))))

# sharpest installed model through MAX_QUALITY
best = None
for k in ("nomos8k-dat-x4", "swinir-realsr-x4"):
    if mgr.is_installed(k):
        best = k
        break
if best:
    cases.append((f"NEW: MAX_QUALITY + {best}", dict(
        factor=FACTOR, mode=Mode.MAX_QUALITY, model_key=best, ai_strength=1.0,
        tile_size=256, enhance=EnhanceParams(sharpen=0.35, denoise=0.12, edge_enhance=0.25))))

for label, kw in cases:
    out, st = upscale(rgb.copy(), UpscaleRequest(**kw), mgr)
    print(f"{label:34s} roundtrip = {rt(out):.2f}x  ({st.seconds:.1f}s)")
