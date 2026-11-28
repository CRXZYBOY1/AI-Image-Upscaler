# PHANTOM UPSCALE — Developer Documentation

## Architecture

```
app/
  main.py                  entry point (QApplication bootstrap)
  core/
    constants.py           theme colours, DPI choices
    settings.py            JSON-persisted user settings
    logging_setup.py       rotating file + stderr logging
    i18n.py                Thai/English string table
    hardware.py            GPU/VRAM/RAM/disk detection, tile sizing
    state.py               AppState: image doc, settings, model manager
  ai_engine/
    engine.py              ModelRunner, tiled inference, content analysis
    pipeline.py            request -> image orchestration + OOM fallback
    postprocess.py         per-mode sharpening / fidelity blending
  image_processing/
    enhance.py             non-destructive slider operators
  face_protection/
    protect.py             Haar detect + conservative original-anchored blend
  text_protection/
    protect.py             text mask + non-generative region restore
  print_engine/
    sizes.py               cm/mm/inch <-> pixels, fit/fill/crop planning
    analyzer.py            quality analysis + print preflight
  color_management/
    icc.py                 LittleCMS (via Pillow) profile conversions
  export/
    exporter.py            PNG/TIFF/PDF writers + read-back verification
  model_manager/
    manager.py             model catalog, download, verify, load (spandrel)
  workers/
    workers.py             QThread wrappers (upscale/export/colour/batch)
  ui/
    theme.py               QSS stylesheet
    widgets.py             Card, LabeledSlider, ImageCanvas
    main_window.py         shell + 9 pages
  tests/
    test_suite.py          pytest suite
assets/
  models/                  AI checkpoints (downloaded at runtime)
  icc/                     drop extra .icc/.icm profiles here
build/
  build.py                 PyInstaller packaging
```

## Data flow

```
open file -> AppState.doc.original (uint8 HxWx3/4)
                 |
UpscaleRequest -> UpscaleWorker -> pipeline.upscale()
                 |   content_profile() -> auto model key
                 |   ModelRunner(model) -> run_tiled() with feather blend
                 |   apply_mode() -> face/text protection
                 v
            AppState.doc.result
                 |
   enhance sliders | ICC conversion (RGB->CMYK) | print frame
                 v
        ExportRequest -> exporter.export() -> verify() read-back
                 v
        ExportReport {ok, checks, errors, warnings} -> UI preflight
```

## Key design decisions

**Tiled inference.** Full-resolution tensors are never pushed to the GPU.
`run_tiled()` walks the image in overlapping tiles, runs each through the
model, and accumulates into a float64 canvas with a feathered mask so the
overlaps blend invisibly. Tile size comes from VRAM
(`hardware.auto_tile_size`, ~40% of VRAM budget) or the user setting.
A tile that raises (OOM, model error) falls back to Lanczos and is counted
in `stats.fallback_tiles`.

**Two-model auto-selection.** `content_profile()` computes saturation,
edge density, straight-line count, unique-colour count, noise and JPEG
blocking. `auto_model_key()` maps that to a checkpoint: no-GAN RealESRNet
for text/logos/fidelity, GAN general x4v3 for photos, DF2K for flat
artwork, animevideo for cartoons.

**Mode post-processing.** `postprocess.apply_mode()` runs after the AI
step. Fidelity mode blends 35% of a plain Lanczos reference back in; text
mode sharpens only the top-decile Laplacian magnitude; portrait mode
suppresses halo overshoot. None of them re-run the network.

**Face protection.** Faces come from OpenCV's Haar cascade on the source.
Inside each face box the output is blended toward a Lanczos upscale of the
original, with strength from the identity slider. No generative face
restoration is used anywhere. If the source face has Laplacian variance
below 25, the pipeline emits a "detail insufficient" warning instead of
claiming fidelity.

**Text protection.** `_text_mask()` finds stroke-like high-contrast
clusters. Inside those regions the output is replaced by a Lanczos
upscale of the source, feathered at the mask edge. The warning text
states which regions were restored.

**Colour.** All conversions go through LittleCMS via
`ImageCms.profileToProfile` — never arithmetic. `out_of_gamut_fraction()`
approximates gamut clipping with an RGB->CMYK->RGB round-trip and a
per-channel mean-difference threshold of 8/255.

**PDF.** Pillow's PDF writer always emits DCTDecode (JPEG), which is
lossy, so `exporter.export_pdf()` builds the PDF with pikepdf directly:
FlateDecode image samples, an `/ICCBased` colour space when a profile is
supplied, page size = trim box + bleed, and crop marks. `verify()` reads
the file back and asserts the filter, colour space, page size and
effective DPI.

**Verification.** Every export is re-opened and checked for pixel
dimensions, colour mode, ICC presence and DPI. A dimension mismatch or
missing profile is an error, not a warning.

## Adding a model

Add a `ModelSpec` to `CATALOG` in `app/model_manager/manager.py` with the
release URL. Only add checkpoints whose licence permits commercial use;
record the licence in `license_note`. If the publisher provides a SHA256,
pin it in `sha256` so `verify()` can do an exact check; otherwise it
reports the digest and does a structural load test.

## Adding a language

Add the string pair to `STRINGS` in `app/core/i18n.py` as
`(thai, english)`, then add the language code to `Settings.language`
handling and the UI combo.

## Tests

```
.venv/Scripts/python.exe -m pytest app/tests -q
```

The AI tests are skipped automatically when no checkpoint is present.
They cover real GPU inference, CPU fallback, and the text-protection
pipeline; everything else runs without models.

## Build

```
.venv/Scripts/python.exe build/build.py
```

Output lands in `build/dist/PhantomUpscale/`. Models are not bundled;
they are downloaded on first run from the Model Manager page.

## Known limits

- 16-bit CMYK TIFF is rejected (Pillow has no 16-bit CMYK encoder) — the
  UI reports it rather than silently downgrading.
- RGBA is flattened onto white for PDF (PDF has no alpha in this path).
- Haar face detection misses profile/rotated faces; those fall through to
  the normal pipeline with a "no faces detected" note.
- LittleCMS's round-trip gamut estimate is approximate; treat the
  percentage as a warning signal, not a guarantee.
