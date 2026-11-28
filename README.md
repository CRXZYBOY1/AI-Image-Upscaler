# CZ-UPSCALER

AI image upscaling and print production for vinyl, sticker and large-format
print shops. Windows 10/11, runs fully offline.

**[Download the latest installer](https://github.com/CRXZYBOY1/AI-Image-Upscaler/releases/latest)** · [Website](https://cz-tools.xyz/upscaler)

Offline-first desktop app for vinyl/sticker/large-format print shops:
real AI super-resolution, conservative face and Thai-text preservation,
ICC colour management, and verified print-ready PNG / TIFF / PDF export.


## Requirements

- Windows 10/11
- Python 3.12 (not 3.13+ — the AI stack has no wheels yet)
- NVIDIA GPU with a recent driver for GPU mode (CPU fallback works)

## Quick start

```bat
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe app\main.py
```

Then open **Model Manager** and download a model (Real-ESRNet x4plus is the
safest default for print work).

## What it does

| Area | Details |
|---|---|
| AI upscale | 1x enhance through 8x, custom resolution, custom print size |
| Modes | Maximum Quality / Balanced / Original Fidelity / Print Production / Text & Logo / Portrait Safe |
| Auto model pick | Analyses saturation, edges, flat colour, noise; picks a GAN or no-GAN net |
| Large images | Tiled inference with feathered blending, auto tile size from VRAM, per-tile OOM fallback, cancel |
| Faces | Opt-in, off by default; anchors to the original, never generates a face |
| Thai text | Detects text regions, restores them with non-generative upscaling |
| Print engine | mm/cm/inch/px, 72–600 DPI, aspect lock, fit/fill/crop/stretch, bleed, safe margin, live frame preview |
| Colour | ICC profiles from the system + your own in `assets/icc/`, RGB↔CMYK via LittleCMS, soft proof, gamut warning, BPC |
| Export | PNG / TIFF (8 & 16-bit, LZW/ZIP, CMYK, ICC) / PDF (lossless Flate + ICCBased, physical page size, bleed, crop marks) |
| Verification | Every export is read back and checked (pixels, mode, ICC, DPI, page size) |
| Preflight | Effective PPI, upscale ratio, text/face risk, gamut, profile presence |

No telemetry, no uploads, no accounts. Customer images never leave the
machine.

## Documentation

- [Thai user manual](docs/USER_MANUAL_TH.md)
- [Developer documentation](docs/DEVELOPER.md)

## Tests

```bat
.venv\Scripts\python.exe -m pytest app\tests -q
```

## Build an executable

```bat
.venv\Scripts\python.exe build\build.py
```

Output: `build\dist\PhantomUpscale\`. Models are downloaded on first run,
not bundled.

## Licence notes

The app code is yours. The AI checkpoints it downloads come from
Real-ESRGAN (BSD-3-Clause) and ESRGAN (Apache-2.0) releases; only
permissively licensed weights are offered. Add your own printer ICC
profiles under the terms your print house gives you.
