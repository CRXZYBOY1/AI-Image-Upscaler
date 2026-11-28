"""High-level pipeline: upscale request -> processed image + stats."""
from __future__ import annotations

import logging
import time

import numpy as np

from app.ai_engine.engine import (
    CancelToken,
    CancelledError,
    EngineError,
    Mode,
    ModelRunner,
    UpscaleRequest,
    UpscaleStats,
    auto_model_key,
    content_profile,
    cv2_resize,
    cv2_resize_to,
    has_text_or_logo,
    run_tiled,
    _GAN_STAIR_MODELS,
)
from app.model_manager.manager import ModelError

log = logging.getLogger(__name__)


def _resolve_device(requested: str) -> str:
    if requested in ("cuda", "cpu"):
        return "cuda:0" if requested == "cuda" else "cpu"
    try:
        import torch

        return "cuda:0" if torch.cuda.is_available() else "cpu"
    except Exception:
        return "cpu"


def _nearest_scale(model_scale: float, factor: float) -> float:
    """ESRGAN nets are x4 (or x2). Pick the net output closest to the request."""
    if model_scale <= 1.5:
        return model_scale  # x1 enhance nets keep size
    candidates = [model_scale, 1.0, model_scale / 2.0]
    return min(candidates, key=lambda s: abs(s - factor))


def upscale(
    img: np.ndarray,
    req: UpscaleRequest,
    manager,
    progress_cb=None,
    cancel: CancelToken | None = None,
) -> tuple[np.ndarray, UpscaleStats]:
    """Main entry. img: uint8 HxWx3 (RGB) or HxWx4 (RGBA)."""
    t0 = time.time()
    stats = UpscaleStats()
    if img is None or img.size == 0:
        raise EngineError("empty image")

    has_alpha = img.ndim == 3 and img.shape[2] == 4
    rgb = img[..., :3] if has_alpha else img
    alpha = img[..., 3] if has_alpha else None
    if alpha is not None:
        rgb = _pad_alpha_border(rgb, alpha)
    h, w = rgb.shape[:2]

    profile = content_profile(rgb)
    stats.content = profile

    # ภาพเก่า: dust/scratch removal runs BEFORE the model on purpose — at
    # source resolution a 1-px scratch still has full contrast and the grain
    # is small, so the detector is reliable (after the upscale the model has
    # already softened the scratch into its own texture). The model then sees
    # a clean plate instead of being asked to amplify the damage.
    if req.model_key != "none" and req.enhance is not None and req.enhance.dust_removal > 0:
        from app.image_processing.oldphoto import remove_dust

        rgb = remove_dust(rgb, req.enhance.dust_removal)

    device = _resolve_device(req.device)
    stats.device_used = device
    if device == "cpu" and req.half:
        req.half = False  # fp16 on CPU is slow/unsupported for these nets

    use_ai = req.model_key != "none"

    # effective factor must be known BEFORE auto model selection: the deblur
    # tier only fires at small factors (its net restores at 1x)
    if req.target_width and req.target_height:
        factor = req.target_width / w
    else:
        factor = float(req.factor)

    key = req.model_key
    if use_ai:
        if key == "auto":
            key = auto_model_key(
                profile, req.mode, is_installed=manager.is_installed, device=device, factor=factor
            )
            stats.warnings.append(f"auto-selected model: {key}")
        if not manager.is_installed(key):
            # the pick (auto or manual) isn't on disk — heavy models ship via
            # Model Manager now, so fall back to the small all-rounder instead
            # of failing the whole job
            fallback = "realesr-general-x4v3" if manager.is_installed("realesr-general-x4v3") else "none"
            stats.warnings.append(
                f"{key} not installed — using {fallback} instead (download it in Model Manager)"
            )
            key = fallback
    else:
        key = "none"
        stats.warnings.append("AI disabled — non-generative Lanczos upscale")
    stats.model_used = key

    # ---- target factor (aspect mismatch: width ratio wins; handled upstream)

    if factor <= 1.0 and req.mode is not Mode.MAX_QUALITY:
        # 1x enhance: still run the net at native scale then downscale back
        pass

    if use_ai:
        try:
            runner = ModelRunner(manager, key, device, half=req.half, tta=req.tta)
        except ModelError as e:
            if device != "cpu":
                stats.warnings.append(f"GPU load failed ({e}); retrying on CPU")
                device = "cpu"
                stats.device_used = "cpu"
                runner = ModelRunner(manager, key, device, half=False, tta=req.tta)
            else:
                raise

        model_scale = runner.scale
        net_factor = _nearest_scale(model_scale, factor) if factor > 1.0 else 1.0

        def fn(t):
            if net_factor == 1.0:
                # x1: run net, then bring back to original size
                r = runner(t)
                return cv2_resize_to(r, t.shape[1], t.shape[0])
            return runner(t)

    else:
        # non-generative path: plain Lanczos per tile (memory-bounded)
        net_factor = min(factor, 8.0)

        def fn(t):
            return cv2_resize(t, net_factor) if net_factor != 1.0 else t

    tile = req.tile_size
    if tile <= 0:
        from app.core.hardware import auto_tile_size

        vram = 0
        if device.startswith("cuda"):
            try:
                import torch

                free, total = torch.cuda.mem_get_info()
                vram = total // 1048576
            except Exception:
                vram = 0
        tile = auto_tile_size(vram, int(net_factor))

    if cancel is not None:
        cancel.check()

    try:
        out_rgb, n_tiles, n_fb = run_tiled(
            fn,
            rgb,
            tile,
            req.tile_overlap,
            net_factor,
            3,
            progress_cb=progress_cb,
            cancel=cancel,
        )
    except Exception as e:
        if device != "cpu":
            stats.warnings.append(f"GPU out of memory ({e}); retrying on CPU")
            device = "cpu"
            stats.device_used = "cpu"
            if use_ai:
                runner = ModelRunner(manager, key, "cpu", half=False, tta=req.tta)
            tile = min(tile, 256)

            def fn2(t):
                if use_ai:
                    r = runner(t)
                    return cv2_resize_to(r, t.shape[1], t.shape[0]) if net_factor == 1.0 else r
                return cv2_resize(t, net_factor) if net_factor != 1.0 else t

            out_rgb, n_tiles, n_fb = run_tiled(
                fn2, rgb, tile, req.tile_overlap, net_factor, 3, progress_cb=progress_cb, cancel=cancel
            )
        else:
            raise EngineError(f"processing failed: {e}") from e

    stats.tiles = n_tiles
    stats.fallback_tiles = n_fb
    if use_ai and getattr(runner, "fp16_degraded", False):
        # fp16 overflowed to NaN; the runner re-ran affected tiles in fp32
        stats.warnings.append("fp16 -> fp32 retry (NaN guard)")
    if use_ai and n_fb:
        # These tiles got a plain Lanczos resize instead of AI output. Say so:
        # a silent fallback looks exactly like "ขยายแล้วแต่ไม่คม".
        stats.warnings.append(
            f"plain resize fallback on {n_fb}/{n_tiles} tiles — "
            f"the model failed there (try a smaller tile size)"
        )

    # ---- bring to exact requested size
    if req.target_width and req.target_height:
        want_w, want_h = req.target_width, req.target_height
    else:
        want_w = max(1, int(round(w * factor)))
        want_h = max(1, int(round(h * factor)))
    if out_rgb.shape[1] != want_w or out_rgb.shape[0] != want_h:
        out_rgb = cv2_resize_to(out_rgb, want_w, want_h)
    if alpha is not None and (alpha.shape[1] != want_w or alpha.shape[0] != want_h):
        # the model only sees RGB; alpha must be matched to the output
        # independently (a native 4x net output skips the RGB resize above)
        alpha = cv2_resize_to(alpha, want_w, want_h)

    # ---- AI strength blend (original upscaled vs AI)
    if 0.0 <= req.ai_strength < 1.0:
        base = cv2_resize_to(rgb, out_rgb.shape[1], out_rgb.shape[0])
        out_rgb = (
            base.astype(np.float32) * (1 - req.ai_strength) + out_rgb.astype(np.float32) * req.ai_strength
        ).astype(np.uint8)

    # ---- mode post-processing
    from app.ai_engine.postprocess import apply_mode

    out_rgb = apply_mode(out_rgb, rgb, req, profile, stats)

    # ---- face handling (runs on the AI path only):
    #   toggle on  -> AI detail with an identity anchor (auto balanced)
    #   toggle off -> face region untouched by AI (non-generative only)
    if use_ai:
        from app.face_protection.protect import protect_faces

        out_rgb = protect_faces(out_rgb, rgb, req, stats)

    # ---- text protection
    if req.text_protection:
        from app.text_protection.protect import protect_text

        out_rgb = protect_text(out_rgb, rgb, req, stats)

    # ---- finishing (คมชัดรอบสุดท้าย) from the work-mode preset / settings:
    # prep ops + the whole sharpening family (edge_enhance + sharpen + the
    # DPI-scaled output sharpen) as ONE float luma session, run AFTER the
    # protections — on the common no-GAN job both protections no-op, so the
    # stack is a single unbroken float session; quantising between the
    # protection pastes and the last pass measurably widens edges and doubles
    # the halo (see enhance.finishing). Runs on the non-AI path too, output
    # pass only — it is deterministic print preparation, not generative
    # enhancement.
    if req.enhance is not None:
        from app.image_processing.enhance import finishing

        if use_ai:
            # anti-alias only matters for GAN nets: they reproduce the source's
            # aliased diagonals as crisp stair steps. The no-GAN nets (realesrnet /
            # SPAN / NAFNet) already have clean edges — blending a median over
            # their output would soften letterforms for nothing.
            if req.enhance.anti_alias > 0 and key not in _GAN_STAIR_MODELS:
                req.enhance.anti_alias = 0.0
            # The sharpening stack was calibrated for the softer lettering that
            # text protection used to paste back. On the no-GAN letterform path the
            # model's lettering is already at its crispness ceiling — the finishing
            # sweep measured edge width 2.00 px at EVERY stack strength while halo
            # climbed 14% -> 26% and psnr fell — so only a fraction of it survives
            # here, enough to finish the photo areas that can share the same job.
            if key not in _GAN_STAIR_MODELS and has_text_or_logo(profile):
                req.enhance.sharpen *= 0.3
                req.enhance.edge_enhance *= 0.3
                req.enhance.output_sharpen *= 0.3
        out_rgb = finishing(out_rgb, req.enhance, use_ai=use_ai)

    # ---- print QC (ตรวจงานอัตโนมัติ): did the AI leave stair steps / blocks
    # the source did not have? Flagged into stats so the UI can offer the
    # safe-model re-run before the file ever reaches the shop.
    stats.qc_flag = _qc_check(rgb, out_rgb)

    if alpha is not None:
        # clean alpha edges after upscale to avoid dark fringes
        alpha = _clean_alpha(alpha, out_rgb)
        out = np.dstack([out_rgb, alpha])
    else:
        out = out_rgb

    stats.seconds = time.time() - t0
    if cancel is not None:
        cancel.check()
    return out, stats


def _pad_alpha_border(rgb: np.ndarray, alpha: np.ndarray, max_grow: int = 96) -> np.ndarray:
    """Carry the visible colour outwards under transparent pixels.

    Sticker / cut-vinyl files are stored with junk (usually black) under the
    transparent margin. The model only ever sees RGB, so that junk bleeds into
    the artwork along the cut line — a dark fringe on every edge, plus the AI
    inventing texture from it. Extending the opaque colour outwards first means
    the model sees a continuous image; alpha is untouched, so the shape is
    unchanged and fully opaque pixels come out byte-identical.

    Grows 1 px per pass and stops early: only the pixels within ~max_grow of the
    boundary matter (that is the deepest a tile net's receptive field reaches).
    """
    import cv2

    if alpha.min() >= 250:  # nothing transparent — the common case
        return rgb
    visible = alpha >= 250
    if not visible.any():
        return rgb  # fully transparent: no colour to carry anywhere
    out = rgb.copy()
    kernel = np.ones((3, 3), np.uint8)
    known = visible.copy()
    for _ in range(max_grow):
        if known.all():
            break
        grown_rgb = cv2.dilate(out, kernel)
        grown_known = cv2.dilate(known.astype(np.uint8), kernel) > 0
        newly = (~known) & grown_known
        if not newly.any():
            break
        out[newly] = grown_rgb[newly]
        known |= newly
    return out


def _clean_alpha(alpha: np.ndarray, rgb: np.ndarray) -> np.ndarray:
    """Un-premultiply artifacts: recolour fully transparent pixels from opaque neighbours."""
    import cv2

    a = alpha.astype(np.float32) / 255.0
    mask = a < 0.98
    if not mask.any():
        return alpha
    opaque = (a >= 0.98).astype(np.uint8)
    if opaque.sum() < 16:
        return alpha
    # dilate the opaque colour field into transparent holes
    k = np.ones((3, 3), np.uint8)
    grown = cv2.dilate(opaque, k, iterations=2)
    if grown.sum() == 0:
        return alpha
    for c in range(3):
        ch = rgb[..., c].astype(np.float32)
        filled = cv2.inpaint(ch.astype(np.uint8), (1 - grown) * 255, 2, cv2.INPAINT_NS)
        ch = np.where(mask, filled.astype(np.float32), ch)
        rgb[..., c] = np.clip(ch, 0, 255).astype(np.uint8)
    return alpha


def _qc_check(src_rgb: np.ndarray, out_rgb: np.ndarray) -> str:
    """Print QC (ตรวจงานอัตโนมัติ): did the model ADD grid-step artifacts?

    Compares the output against a plain Lanczos upscale of the same source —
    a "harmless upscale" reference. Stair steps on diagonals, re-created JPEG
    blocks or GAN texture grid all raise the 8px-grid discontinuity ratio
    above what an honest upscale of this exact source produces. Measured at
    the output's own 8px pitch AND at the source blocks' magnified pitch
    (8 x scale), on a centre 512 window.

    Returns '' when clean, 'stair' when the output carries steps the source
    did not have. A clean vector-looking source upscaled smoothly never
    reaches the margin, so flat artwork is not punished for having edges.
    """
    import cv2

    sh, sw = src_rgb.shape[:2]
    scale = out_rgb.shape[1] / max(1, sw)

    def grid_ratio(g: np.ndarray, step: int) -> float:
        if g.shape[0] < step * 2 + 8 or g.shape[1] < step * 2 + 8:
            return 1.0
        d_v = np.abs(np.diff(g.astype(np.float32), axis=0))
        d_h = np.abs(np.diff(g.astype(np.float32), axis=1))
        return float(
            max(
                d_v[step - 1 :: step].mean() / max(1e-6, d_v.mean()),
                d_h[:, step - 1 :: step].mean() / max(1e-6, d_h.mean()),
            )
        )

    def centre_window(img: np.ndarray) -> np.ndarray:
        h, w = img.shape[:2]
        wy, wx = max(0, (h - 512) // 2), max(0, (w - 512) // 2)
        return img[wy : wy + 512, wx : wx + 512]

    w_src = centre_window(src_rgb)
    w_out = centre_window(out_rgb)
    g_src = cv2.cvtColor(w_src, cv2.COLOR_RGB2GRAY)
    g_out = cv2.cvtColor(w_out, cv2.COLOR_RGB2GRAY)
    g_ref = cv2.cvtColor(
        cv2.resize(w_src, (w_out.shape[1], w_out.shape[0]), interpolation=cv2.INTER_LANCZOS4),
        cv2.COLOR_RGB2GRAY,
    )
    step_out = max(8, int(round(8 * scale)))
    out_ratio = max(grid_ratio(g_out, 8), grid_ratio(g_out, step_out))
    ref_ratio = max(grid_ratio(g_ref, 8), grid_ratio(g_ref, step_out))
    if out_ratio >= 1.35 and out_ratio >= ref_ratio + 0.3:
        return "stair"
    # signal 2 — stair steps on diagonals are 1-px crisp, so the output's
    # edge crispness (|Laplacian| over strong-edge pixels) far exceeds what a
    # plain Lanczos upscale of the same source produces. A genuinely sharper
    # SR output stays well under this margin (measured DAT vs Lanczos ~1.6x);
    # a nearest-neighbour staircase blows past it.
    def edge_crispness(g: np.ndarray) -> float:
        gx = cv2.Sobel(g, cv2.CV_32F, 1, 0, ksize=3)
        gy = cv2.Sobel(g, cv2.CV_32F, 0, 1, ksize=3)
        strong = cv2.magnitude(gx, gy) >= np.percentile(cv2.magnitude(gx, gy), 92)
        lap = np.abs(cv2.Laplacian(g, cv2.CV_32F))
        return float(lap[strong].mean()) if strong.any() else 0.0

    out_crisp, ref_crisp = edge_crispness(g_out), edge_crispness(g_ref)
    if ref_crisp > 0 and out_crisp >= ref_crisp * 1.8:
        return "stair"
    return ""
