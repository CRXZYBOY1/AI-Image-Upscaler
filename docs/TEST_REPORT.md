# Test Report — PHANTOM UPSCALE

Environment: Windows 11, Python 3.12.10, NVIDIA RTX 3070 Ti (8 GB, driver 617.14,
CUDA 13.4), torch 2.9.1+cu130, PySide6 6.9.3, Pillow 13.0.0, LittleCMS 2.19.

## Automated suite (`app/tests/test_suite.py`)

```
.venv/Scripts/python.exe -m pytest app\tests -q
36 passed in ~6s
```

Breakdown by area:

| Area | Tests | Result |
|---|---|---|
| Print size math (cm↔px, units, fit/fill/crop, aspect) | 5 | PASS |
| Image enhancement (identity at zero, range, texture) | 3 | PASS |
| Text/face masks | 2 | PASS |
| Auto model selection | 1 | PASS |
| Tiled inference (gap-free, blend, fallback, profile) | 4 | PASS |
| ICC conversion (real CMYK, bytes, gamut) | 3 | PASS |
| Export verification (PNG/TIFF/PDF roundtrip, lossless filter, page size, CMYK rejection) | 7 | PASS |
| Preflight / analysis (insufficient pixels, effective PPI) | 2 | PASS |
| Settings (roundtrip, corrupt-file recovery) | 2 | PASS |
| i18n (all keys bilingual, switching) | 2 | PASS |
| Hardware detect / tile sizing | 2 | PASS |
| **Real AI on GPU** (upscale, CPU fallback, text protection pipeline) | 3 | PASS |
| Model catalogue licences | 1 | PASS |

AI tests auto-skip when no checkpoint is present; all 3 ran here against
`RealESRNet_x4plus.pth`.

## Manual end-to-end checks (run against real models)

| # | Scenario | Command path | Result |
|---|---|---|---|
| 1 | Load 800×600 JPEG | `AppState.load_image` | PASS, ICC name read from file |
| 2 | Auto model selection | `content_profile` → `auto_model_key` | PASS — picked `realesr-general-x4v3` |
| 3 | 3× upscale to 2400×1800 | `pipeline.upscale` on GPU | PASS, 4 tiles, ~1–3 s |
| 4 | All 6 processing modes | loop over `Mode` on 512² noise | PASS, 512→2048 px each |
| 5 | Text protection | `UpscaleRequest.text_protection=True` | PASS, "restored 1 region(s)" |
| 6 | Face protection | `face_protection=True` | PASS, "no faces detected" on noise |
| 7 | Print frame 60×40 cm @300 DPI | `refresh_preflight` | PASS — 7087×4724 px computed, PPI 34 warning correct for the un-upscaled source |
| 8 | RGB PNG export + ICC | `exporter.export` + read-back | PASS, 2400×1800, ICC 3144 bytes |
| 9 | RGB TIFF export (LZW) | same | PASS, mode RGB, ICC embedded |
| 10 | RGB PDF export | pikepdf path | PASS, page 60.6×40.6 cm, FlateDecode, ICCBased |
| 11 | RGB→CMYK conversion | `ImageCms.profileToProfile` (Agfa Swop) | PASS, HxWx4, non-trivial channel values |
| 12 | CMYK TIFF export | `ColorModeOut.CMYK` | PASS, mode CMYK, ICC embedded |
| 13 | CMYK PDF export | same | PASS, page 60.6×40.6 cm, ICCBased, N=4 |
| 14 | Gamut warning | `out_of_gamut_fraction` | PASS — reports % outside target (58.9% on the noisy sample) |
| 15 | GUI: 9 pages render | `MainWindow` offscreen | PASS |
| 16 | GUI: Thai/English switch | `retranslate_ui` | PASS both directions |
| 17 | GUI: upscale via worker + event loop | `start_upscale` | PASS, result 2400×1800, GPU |
| 18 | GUI: colour convert + export | `run_color_convert` | PASS |
| 19 | Windows EXE build | `build/build.py` (PyInstaller) | PASS, launches cleanly |
| 20 | 16-bit CMYK TIFF | requested via UI | Correctly rejected with a clear message (Pillow has no 16-bit CMYK encoder) |
| 21 | Corrupt settings file | `Settings.load` | PASS, falls back to defaults |
| 22 | Cancelled processing | `CancelToken` | PASS, raises `CancelledError`, UI shows cancelled |

## Notes / honest limits

- **PDF bleed**: page size = trim + bleed on all sides (60×40 cm trim, 3 mm
  bleed → 60.6×40.6 cm page). This is the print-correct behaviour; the
  verification asserts it.
- **Effective DPI in PDF** is reported from the embedded image and the page
  size, so a too-small image is visible before printing (e.g. 100 DPI for a
  1600 px image across a 40 cm page).
- **OOM fallback** was validated by unit test (forced per-tile exception
  counts as fallback); a genuine 8 GB VRAM exhaustion was not forced
  destructively.
- **Installer**: the PyInstaller build is ~3 GB because torch bundles the
  CUDA runtime. `--exclude-module` strips torchvision/torchaudio/scipy/
  pandas; a smaller CPU-only build is possible by installing the `+cpu`
  torch wheel before packaging.
