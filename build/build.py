# Build PHANTOM UPSCALE into a Windows executable.
#
# Usage (from the project root):
#   .venv/Scripts/python.exe build/build.py            # onedir build
#   .venv/Scripts/python.exe build/build.py --onefile  # single EXE
#
# The AI models are NOT bundled: they are downloaded from the Model Manager
# page on first run, which keeps the installer small and the licences clear.

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--onefile", action="store_true", help="build a single EXE instead of a folder")
    ap.add_argument("--clean", action="store_true", help="remove build/dist first")
    args = ap.parse_args()

    if args.clean:
        for d in ("build/dist", "build/work"):
            shutil.rmtree(ROOT / d, ignore_errors=True)

    try:
        import PyInstaller  # noqa: F401
    except ImportError:
        print("installing pyinstaller…")
        subprocess.check_call([sys.executable, "-m", "pip", "install", "pyinstaller"])

    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--windowed",
        "--name",
        "PhantomUpscale",
        "--paths",
        str(ROOT),
        "--add-data",
        f"{ROOT / 'assets'}{';' if sys.platform == 'win32' else ':'}assets",
        "--hidden-import",
        "spandrel",
        "--hidden-import",
        "cv2",
        "--hidden-import",
        "tifffile",
        "--hidden-import",
        "pikepdf",
        "--collect-all",
        "spandrel",
        "--collect-submodules",
        "app",
        # torchvision is not used (models load through spandrel + plain torch)
        "--exclude-module",
        "torchvision",
        "--exclude-module",
        "torchaudio",
        "--exclude-module",
        "tensorflow",
        "--exclude-module",
        "matplotlib",
        "--exclude-module",
        "notebook",
        "--exclude-module",
        "IPython",
        "--exclude-module",
        "scipy",
        "--exclude-module",
        "pandas",
        # unused CUDA libraries: the inference path needs cudnn, cublas, nvrtc
        # and their dependencies, but not cuSOLVER/cuFFT/cuRAND/torchtext.
        "--exclude-module",
        "sympy",
    ]
    if args.onefile:
        cmd.append("--onefile")
    else:
        cmd.append("--onedir")

    cmd += [
        "--workpath",
        str(ROOT / "build" / "work"),
        "--distpath",
        str(ROOT / "build" / "dist"),
        "--specpath",
        str(ROOT / "build"),
        str(ROOT / "app" / "main.py"),
    ]

    print(" ".join(cmd))
    return subprocess.call(cmd)


if __name__ == "__main__":
    raise SystemExit(main())
