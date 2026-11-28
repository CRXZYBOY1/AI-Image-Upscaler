"""E2E: full pipeline with CodeFormer face restore on GPU (final round)."""
import sys
import time

sys.path.insert(0, ".")

import cv2
import numpy as np

from app.ai_engine.engine import Mode, UpscaleRequest
from app.ai_engine.face_restore import detect_faces_yunet
from app.ai_engine.pipeline import upscale
from app.core.settings import Settings
from app.model_manager.manager import ModelManager

OUT = "build/_e2e_face"

src = cv2.imread(f"{OUT}/face.jpg")
rgb = cv2.cvtColor(src, cv2.COLOR_BGR2RGB)
small = cv2.resize(rgb, (rgb.shape[1] // 5, rgb.shape[0] // 5), interpolation=cv2.INTER_AREA)
cv2.imwrite(f"{OUT}/lowres5.jpg", cv2.cvtColor(small, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, 30])
low = cv2.cvtColor(cv2.imread(f"{OUT}/lowres5.jpg"), cv2.COLOR_BGR2RGB)
print("source:", low.shape)

mgr = ModelManager(Settings().model_dir())

t0 = time.time()
out_off, s_off = upscale(
    low.copy(),
    UpscaleRequest(factor=5.0, mode=Mode.BALANCED, model_key="realesr-general-x4v3",
                   face_protection=False, tile_size=256),
    mgr,
)
t_off = time.time() - t0

t0 = time.time()
out_on, s_on = upscale(
    low.copy(),
    UpscaleRequest(factor=5.0, mode=Mode.BALANCED, model_key="realesr-general-x4v3",
                   face_protection=True, identity_protection=0.5, tile_size=256),
    mgr,
)
t_on = time.time() - t0

print("OFF: %.1fs |" % t_off, [w for w in s_off.warnings if "face" in w.lower()])
print("ON : %.1fs |" % t_on, [w for w in s_on.warnings if "face" in w.lower() or "CodeFormer" in w])


def lap_var(img, box, scale):
    x, y, w, h = box
    p = img[int(y * scale):int((y + h) * scale), int(x * scale):int((x + w) * scale)]
    return float(cv2.Laplacian(cv2.cvtColor(p, cv2.COLOR_RGB2GRAY), cv2.CV_64F).var())


box = detect_faces_yunet(low)[0]
print("box:", box)
print("sharpness OFF: %.1f   ON: %.1f" % (lap_var(out_off, box, 5.0), lap_var(out_on, box, 5.0)))

cv2.imwrite(f"{OUT}/result_off5.png", cv2.cvtColor(out_off, cv2.COLOR_RGB2BGR))
cv2.imwrite(f"{OUT}/result_on5.png", cv2.cvtColor(out_on, cv2.COLOR_RGB2BGR))

x, y, w, h = box
m = 40
X0, Y0 = max(0, int(x * 5.0) - m), max(0, int(y * 5.0) - m)
X1, Y1 = int((x + w) * 5.0) + m, int((y + h) * 5.0) + m
a = out_off[Y0:Y1, X0:X1]
b = out_on[Y0:Y1, X0:X1]
hmin = min(a.shape[0], b.shape[0])
wmin = min(a.shape[1], b.shape[1])
gap = np.full((hmin, 8, 3), 255, np.uint8)
combo = np.hstack([a[:hmin, :wmin], gap, b[:hmin, :wmin]])
cv2.imwrite(f"{OUT}/compare.png", cv2.cvtColor(combo, cv2.COLOR_RGB2BGR))
print("saved compare.png", combo.shape)
