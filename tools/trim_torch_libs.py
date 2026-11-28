"""Post-build trim: keep the installer small whatever the dev folder holds.

Two guards, both required before every ISCC compile:

1. torch/lib DLLs that this app never maps (runtime-verified with WMI module
   enumeration while the packaged app ran upscale + face restore):
     cusolverMg64_12.dll, cufftw64_12.dll, nvperf_host.dll, nvperf_client.dll,
     nvToolsExt64_1.dll, libiompstubs5md.dll
   (~118 MB). Every other DLL there is transitively imported by
   torch_cuda.dll at startup, so this list must stay conservative.

2. Optional AI models. The two sharp transformer models (SwinIR 136 MB,
   Nomos8k DAT 295 MB) plus the non-default ESRGAN checkpoints are Model
   Manager downloads, NOT installer payload — a dev machine legitimately has
   them in assets/models (that's also where tests run from), so the build
   must strip them here instead of relying on the source folder being clean.
   Losing them from dist saves ~570 MB of installer. The 4 MB SPAN model does
   ship: it is the only usable photo model on a machine with no GPU, and it
   costs almost nothing in size.

Usage:  python tools/trim_torch_libs.py [dist/CZUpscaler]
"""
from __future__ import annotations

import sys
from pathlib import Path

SAFE_TO_DELETE_DLLS = (
    "cusolverMg64_12.dll",
    "cufftw64_12.dll",
    "nvperf_host.dll",
    "nvperf_client.dll",
    "nvToolsExt64_1.dll",
    "libiompstubs5md.dll",
)

# Optional models — downloaded on demand from the Model Manager page.
# The five below ship in the installer (small + needed by every job).
MODELS_THAT_SHIP = (
    "RealESRNet_x4plus.pth",
    "realesr-general-x4v3.pth",
    "realesr-animevideov3.pth",
    "4xNomosUni_span_multijpg.safetensors",
    "yunet_2023mar.onnx",
)


def _trim_dlls(lib_dir: Path) -> int:
    saved = 0
    for name in SAFE_TO_DELETE_DLLS:
        f = lib_dir / name
        if f.exists():
            saved += f.stat().st_size
            f.unlink()
    return saved


def _trim_models(models_dir: Path) -> int:
    if not models_dir.is_dir():
        return 0
    saved = 0
    for f in sorted(models_dir.iterdir()):
        if f.is_file() and f.name not in MODELS_THAT_SHIP:
            saved += f.stat().st_size
            print(f"removed optional model {f.name} ({f.stat().st_size / 1048576:.0f} MB)")
            f.unlink()
    return saved


def _strip_dev_sets(internal: Path) -> int:
    """The whole assets/ folder is datas in the spec, so dev-experiment sets get
    bundled too. 'models V2' is the old ONNX experiment set: the app never
    reads it (only tools/_e2e benchmarks do) — it must never ship."""
    saved = 0
    for name in ("models V2",):
        d = internal / "assets" / name
        if d.is_dir():
            saved += sum(f.stat().st_size for f in d.rglob("*") if f.is_file())
            import shutil

            shutil.rmtree(d)
            print(f"removed dev set {name} ({saved / 1048576:.0f} MB)")
    return saved


def main() -> int:
    root = Path(sys.argv[1] if len(sys.argv) > 1 else "dist/CZUpscaler")
    if not root.is_dir():
        print(f"not found: {root}")
        return 1
    internal = root / "_internal"
    dll_saved = _trim_dlls(internal / "torch" / "lib")
    model_saved = _trim_models(internal / "assets" / "models")
    dev_saved = _strip_dev_sets(internal)
    total = dll_saved + model_saved + dev_saved
    print(f"reclaimed {total / 1048576:.0f} MB "
          f"(dlls {dll_saved / 1048576:.0f} + models {model_saved / 1048576:.0f} + dev sets {dev_saved / 1048576:.0f})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
