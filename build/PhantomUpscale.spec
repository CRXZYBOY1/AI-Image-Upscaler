# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_submodules
from PyInstaller.utils.hooks import collect_all

datas = [('C:/Users/CRXZY/Desktop/AI Image Upscaler/assets', 'assets')]
binaries = []
hiddenimports = ['spandrel', 'cv2', 'tifffile', 'pikepdf']
hiddenimports += collect_submodules('app')
tmp_ret = collect_all('spandrel')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]
tmp_ret = collect_all('spandrel_extra_arches')  # DAT/HAT-era arches (optional pkg)
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]

# --- installer-size guard ------------------------------------------------
# DO NOT exclude torch submodules here. v1.0.1 tried this (torch.distributed,
# torch.jit, torch.onnx, …) to shave megabytes; spandrel imports
# torch.distributed transitively when loading a checkpoint, so the frozen app
# then failed EVERY model with "failed to load model" while dev mode still
# worked (the venv has the modules) — a bug only the customer's machine saw.
# The size win from module excludes was ~0 anyway (measured); the real win was
# deleting unused torch/lib DLLs (tools/trim_torch_libs.py) after the build.
excludes: list[str] = []


a = Analysis(
    ['C:/Users/CRXZY/Desktop/AI Image Upscaler/app/main.py'],
    pathex=['C:/Users/CRXZY/Desktop/AI Image Upscaler'],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='CZUpscaler',
    icon='../assets/app_icon.ico',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='CZUpscaler',
)
