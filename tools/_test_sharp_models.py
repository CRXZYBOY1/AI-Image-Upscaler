"""Download + load + run the two sharp community models end-to-end."""
import os, sys, tempfile, time
os.environ["APPDATA"] = tempfile.mkdtemp(prefix="cz_sharp_")
sys.path.insert(0, ".")
import numpy as np

from app.model_manager.manager import ModelManager, ModelSpec, BY_KEY

# temp specs so we don't need CATALOG edits yet
TEST = {
    "swinir-realsr-x4": ModelSpec(
        key="swinir-realsr-x4", name="SwinIR Real-SR x4",
        url="https://github.com/JingyunLiang/SwinIR/releases/download/v0.0/003_realSR_BSRGAN_DFOWMFC_s64w8_SwinIR-L_x4_GAN.pth",
        size_mb=256, scale=4, vram_mb=3000, arch="SwinIR",
        license_note="Apache-2.0", tags=("photo", "sharp"),
    ),
    "nomos8k-dat-x4": ModelSpec(
        key="nomos8k-dat-x4", name="Nomos8k DAT x4",
        url="https://huggingface.co/tobstudios/4xNomos8kDAT/resolve/main/4xNomos8kDAT.pth",
        size_mb=309, scale=4, vram_mb=3000, arch="DAT",
        license_note="CC-BY-4.0", tags=("photo", "sharp"),
    ),
}
BY_KEY.update(TEST)

try:
    from spandrel_extra_arches import install
    install()
    print("extra arches installed")
except ImportError:
    print("NO EXTRA ARCHES")

mm = ModelManager(__import__("pathlib").Path(os.environ["APPDATA"]) / "models")
rng = np.random.default_rng(7)
# low-res gradient-ish image with edges
img = np.zeros((64, 64, 3), dtype=np.float32)
img[:, :32] = 0.3; img[:, 32:] = 0.8
img[16:48, 16:48] = 0.5

import torch
for key in TEST:
    t0 = time.time()
    path = mm.download(key, progress_cb=lambda d, t: None)
    print(f"[{key}] downloaded {path.stat().st_size/1048576:.0f}MB in {time.time()-t0:.0f}s")
    desc, model = mm.load(key, "cpu")
    print(f"[{key}] arch={desc.architecture} scale={desc.scale}")
    t0 = time.time()
    t = torch.from_numpy(img.transpose(2, 0, 1)[None]).float()
    with torch.no_grad():
        out = model(t)
    arr = out[0].numpy().transpose(1, 2, 0)
    print(f"[{key}] upscaled -> {arr.shape[1]}x{arr.shape[0]} in {time.time()-t0:.1f}s")
    assert arr.shape[0] == 256 and arr.shape[1] == 256
    mm.unload(key)
print("ALL SHARP MODELS OK")
