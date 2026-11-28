"""Non-destructive image enhancement tools.

Every slider is identity at 0. All operations work on the current buffer,
never on the original; the original array is never modified in place.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass
class EnhanceParams:
    sharpen: float = 0.0
    denoise: float = 0.0
    deblur: float = 0.0
    jpeg_fix: float = 0.0
    texture_preserve: float = 0.5
    edge_enhance: float = 0.0
    anti_alias: float = 0.0
    halo_suppress: float = 0.0
    banding_reduce: float = 0.0
    chroma_denoise: float = 0.0
    skin_protect: float = 0.5
    # output sharpening (คมรอบสุดท้าย): carried here but executed by the
    # pipeline as the very last pass, at the final print pixel size
    output_sharpen: float = 0.0
    output_dpi: float = 0.0
    # ภาพเก่า (old photo): faded-colour recovery + dust/scratch removal
    color_restore: float = 0.0
    dust_removal: float = 0.0


def _prep(out, p: EnhanceParams):
    """Colour/denoise/deblock passes, before any edge is touched.

    ภาพเก่า: colour is recovered before the tonal passes read the image.
    (Dust/scratch removal is NOT here — the pipeline runs it before the AI
    model, where defects still have full contrast; see pipeline.upscale.)
    """
    if p.color_restore > 0:
        from app.image_processing.oldphoto import restore_color

        out = restore_color(out, p.color_restore)
    if p.denoise > 0:
        out = _denoise(out, p.denoise, p.texture_preserve)
    if p.chroma_denoise > 0:
        out = _chroma_denoise(out, p.chroma_denoise)
    if p.jpeg_fix > 0:
        out = _deblock(out, p.jpeg_fix)
    if p.deblur > 0:
        out = _deblur(out, p.deblur)
    if p.banding_reduce > 0:
        out = _dither_bands(out, p.banding_reduce)
    return out


def enhance(img, p: EnhanceParams):
    """Apply the enabled adjustments. img: uint8 HxWx3 RGB."""
    if img is None:
        return img
    out = _prep(img, p)
    # The sharpening family runs as ONE float luma session (_luma_finish):
    # quantising to uint8 between the passes lets each pass sharpen the
    # previous pass's rounding steps — measured on the photo board, that
    # doubles the halo (1.3 -> 2.7%) and widens the 10-90% edge.
    if p.edge_enhance > 0 or p.sharpen > 0:
        out = _luma_finish(out, p.edge_enhance, p.sharpen, p.skin_protect)
    if p.halo_suppress > 0:
        # after the session on purpose: it damps the overshoot sharpening
        # just made — exactly its job (it used to sit between the passes)
        out = _halo_suppress(out, p.halo_suppress)
    # anti-alias MUST be the last word on edges: sharpening after it would
    # re-create the very staircase the AA just removed (SwinIR's GAN edges on
    # flat artwork read as "ขอบแตก" exactly because of this order).
    if p.anti_alias > 0:
        out = _anti_alias(out, p.anti_alias)
    return out


def finishing(img, p: EnhanceParams, use_ai: bool = True):
    """The preset finishing as the production pipeline runs it — AFTER the
    face/text protections: prep, then edge_enhance + _sharpen + the DPI-scaled
    output sharpen as ONE float luma session, then halo/AA.

    Whole-family fusion behind the protections keeps the common no-GAN job a
    single unbroken float session (both protections no-op there), instead of
    quantising between the protection pastes and the last pass — which
    measurably widens edges and doubles the halo. On the non-AI path only the
    output pass runs: that path promises a pixel-faithful resize.
    """
    if img is None:
        return img
    out_a = p.output_sharpen if p.output_dpi > 0 else 0.0
    if not use_ai:
        return _luma_finish(img, 0.0, 0.0, 0.0, a_out=out_a, dpi=p.output_dpi)
    out = _prep(img, p)
    out = _luma_finish(out, p.edge_enhance, p.sharpen, p.skin_protect, a_out=out_a, dpi=p.output_dpi)
    if p.halo_suppress > 0:
        out = _halo_suppress(out, p.halo_suppress)
    if p.anti_alias > 0:
        out = _anti_alias(out, p.anti_alias)
    return out


# ---------------------------------------------------------------- operators


def _denoise(img, amount: float, texture_keep: float):
    """Bilateral denoise; texture_keep limits smoothing on detail-rich areas."""
    import cv2

    d = int(3 + 6 * amount)
    sigma = 10 + 60 * amount
    out = cv2.bilateralFilter(img, d, sigma, sigma)
    if texture_keep > 0:
        # keep original where local detail is strong
        g = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY).astype(np.float32)
        detail = np.abs(cv2.Laplacian(g, cv2.CV_32F))
        detail = detail / (detail.max() + 1e-6)
        keep = np.clip(detail * 4.0 * texture_keep, 0, 1)[..., None]
        out = (img.astype(np.float32) * keep + out.astype(np.float32) * (1 - keep)).astype(np.uint8)
    return out


def _chroma_denoise(img, amount: float):
    """Reduce colour noise while preserving luma detail (YCbCr smoothing)."""
    import cv2

    ycrcb = cv2.cvtColor(img, cv2.COLOR_RGB2YCrCb)
    y, cr, cb = cv2.split(ycrcb)
    k = 3 + 4 * int(round(amount * 4))
    cr = cv2.medianBlur(cr, k if k % 2 == 1 else k + 1)
    cb = cv2.medianBlur(cb, k if k % 2 == 1 else k + 1)
    return cv2.cvtColor(cv2.merge([y, cr, cb]), cv2.COLOR_YCrCb2RGB)


def _deblock(img, amount: float):
    """Remove 8x8 JPEG blocking."""
    import cv2

    # light blur then edge-preserving merge kills grid steps
    blur = cv2.GaussianBlur(img, (0, 0), 0.6 + amount)
    return cv2.addWeighted(img, 1 - 0.5 * amount, blur, 0.5 * amount, 0)


def _deblur(img, amount: float):
    """Richardson-Lucy-ish unsharp with large radius (no external deps)."""
    import cv2

    radius = 1.0 + 2.0 * amount
    blur = cv2.GaussianBlur(img, (0, 0), radius)
    g = cv2.cvtColor(cv2.absdiff(img, blur), cv2.COLOR_RGB2GRAY).astype(np.float32)
    g = np.clip(g / (g.max() + 1e-6) * 2.0, 0, 1)[..., None]
    out = img.astype(np.float32) + (img.astype(np.float32) - blur.astype(np.float32)) * (1.5 * amount) * g
    return np.clip(out, 0, 255).astype(np.uint8)


def _dither_bands(img, amount: float):
    """Break up smooth gradients that band when printed."""
    import cv2

    noise = np.random.default_rng(0).normal(0, 1.0 + 3.0 * amount, img.shape[:2]).astype(np.float32)
    noise = cv2.GaussianBlur(noise, (0, 0), 0.8)[..., None]
    luma = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY).astype(np.float32)
    flat = (cv2.Laplacian(luma, cv2.CV_32F) < 1.0).astype(np.float32)[..., None]
    return np.clip(img.astype(np.float32) + noise * flat * amount * 1.5, 0, 255).astype(np.uint8)


def _edge_enhance(img, amount: float):
    """Single-pass convenience wrapper — see _luma_finish."""
    return _luma_finish(img, amount, 0.0, 0.0)


def _anti_alias(img, amount: float):
    """Remove stair-step ('jaggy') edges while keeping the edge position.

    Median wins over a gaussian here, measured on a SwinIR staircase: a
    gaussian sigma 0.6 flattens the steps but costs 74% of the image
    sharpness (28.7 -> 7.5 Laplacian), while a 3x3 median blend cuts the
    staircase at a fraction of that cost — a median snaps edges back to their
    dominant direction instead of smearing them.
    """
    import cv2

    amount = float(min(1.0, max(0.0, amount)))
    if amount <= 0:
        return img
    med = cv2.medianBlur(img, 3)
    w = 0.4 + 0.5 * amount
    return cv2.addWeighted(med, w, img, 1.0 - w, 0)


def _edge_mask_gray(g: np.ndarray, floor: float = 0.0):
    """Soft mask of real edges, from a float grey plane (luma gradient
    magnitude, percentile-normalised).

    Sharpening flat areas is what turns noise and JPEG residue into visible
    defects (คมแล้วแตก), so every sharpening pass is gated by this. The floor
    lets flat areas keep a little bite when the caller wants it.
    """
    import cv2

    gx = cv2.Sobel(g, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(g, cv2.CV_32F, 0, 1, ksize=3)
    mag = cv2.GaussianBlur(cv2.magnitude(gx, gy), (0, 0), 1.0)
    lo, hi = np.percentile(mag, 60), np.percentile(mag, 97)
    m = np.clip((mag - lo) / max(hi - lo, 1e-6), 0.0, 1.0)
    return (floor + (1.0 - floor) * m)[..., None]


def _edge_mask(img, floor: float = 0.0):
    import cv2

    return _edge_mask_gray(cv2.cvtColor(img, cv2.COLOR_RGB2GRAY).astype(np.float32), floor)


def _luma_finish(img, a_edge: float, a_sharp: float, skin_protect: float, a_out: float = 0.0, dpi: float = 0.0):
    """The sharpening family as ONE float32 session on the luma plane.

    Two measured reasons the passes cannot run as separate uint8 RGB passes:

    - Luma only: a per-channel RGB unsharp overshoots each channel on its own
      and paints colour fringes (magenta/cyan) on red/white and yellow/blue
      edges. Every delta here is computed from the luma plane and added
      equally to R, G and B — equal deltas cannot move Cr/Cb at all (photo
      board: 977 -> 1049 Laplacian, halo 2.8 -> 1.3%, chroma psnr 35.8 -> 36.1).
    - One session: quantising to uint8 between the passes lets the next pass
      sharpen the previous pass's rounding steps — halo 1.3 -> 2.7% and a
      wider 10-90% edge on the same board. The combined delta is applied and
      clipped once, at the very end.

    Passes, in pipeline order (each reads the luma the previous one left):
      edge_enhance  sigma 1.0, gated by the |luma delta| (absdiff gate)
      sharpen       sigma 1.0, edge-masked, skin-tone protected
      output        the LAST pass, run at the final print pixel size: every
                    earlier resize softens edges, and a print shop compensates
                    with one final sharpening whose radius follows the print
                    DPI — a 150 dpi banner viewed from a metre wants a wider
                    halo than a 300 dpi handout (sigma 0.7..2.2), edge-masked
                    with a small floor so flat fills keep a little bite.
    """
    import cv2

    a_edge, a_sharp, a_out = float(a_edge), float(a_sharp), float(min(1.0, max(0.0, a_out)))
    if img is None or (a_edge <= 0 and a_sharp <= 0 and a_out <= 0):
        return img
    g = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY).astype(np.float32)
    delta = np.zeros_like(g)
    if a_edge > 0:
        blur = cv2.GaussianBlur(g, (0, 0), 1.0)
        d = g - blur
        delta += d * a_edge * np.clip(np.abs(d) / (np.abs(d).max() + 1e-6) * 3.0, 0, 1)
        g = g + delta
    if a_sharp > 0:
        blur = cv2.GaussianBlur(g, (0, 0), 1.0)
        d = g - blur
        m = _edge_mask_gray(g)[..., 0]
        if skin_protect > 0:
            m = m * (_skin_mask(img)[..., 0] * skin_protect + (1 - skin_protect))
        delta += d * a_sharp * m
        g = g + delta
    if a_out > 0:
        dpi = float(min(max(dpi, 72.0), 600.0))
        blur = cv2.GaussianBlur(g, (0, 0), min(2.2, max(0.7, dpi / 220.0)))
        d = g - blur
        delta += d * a_out * _edge_mask_gray(g, floor=0.1)[..., 0]
    return np.clip(img.astype(np.float32) + delta[..., None], 0, 255).astype(np.uint8)


def output_sharpen(img, dpi: float, amount: float):
    """Single-pass convenience wrapper (DPI-scaled last unsharp) — see _luma_finish."""
    return _luma_finish(img, 0.0, 0.0, 0.0, a_out=amount, dpi=dpi)


def _halo_suppress(img, amount: float):
    import cv2

    mean = cv2.blur(img.astype(np.float32), (7, 7))
    diff = img.astype(np.float32) - mean
    pull = diff * np.clip(amount, 0, 1) * 0.8
    return np.clip(img.astype(np.float32) - pull, 0, 255).astype(np.uint8)


def _sharpen(img, amount: float, skin_protect: float):
    """Single-pass convenience wrapper — see _luma_finish."""
    return _luma_finish(img, 0.0, amount, skin_protect)


def _skin_mask(img):
    """Soft mask of skin-tone pixels (YCbCr heuristic)."""
    import cv2

    ycrcb = cv2.cvtColor(img, cv2.COLOR_RGB2YCrCb).astype(np.float32)
    y, cr, cb = ycrcb[..., 0], ycrcb[..., 1], ycrcb[..., 2]
    m = ((cr > 135) & (cr < 180) & (cb > 85) & (cb < 135) & (y > 60)).astype(np.float32)
    m = cv2.GaussianBlur(m, (0, 0), 3.0)
    return (1.0 - m)[..., None]


# ---------------------------------------------------------------- auto enhance


def auto_enhance(img) -> tuple[np.ndarray, EnhanceParams]:
    """Analyse the image and pick conservative enhancement values."""
    import cv2

    g = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY).astype(np.float32)
    lap_var = cv2.Laplacian(g, cv2.CV_32F).var()
    blur = cv2.GaussianBlur(g, (3, 3), 0)
    noise = np.abs(g - blur).mean()
    p = EnhanceParams()
    if lap_var < 120:
        p.sharpen = 0.35
        p.edge_enhance = 0.25
    if noise > 6:
        p.denoise = min(0.6, noise / 40.0)
        p.chroma_denoise = 0.3
    if noise < 1.2 and lap_var < 60:
        p.deblur = 0.25
    return enhance(img, p), p
