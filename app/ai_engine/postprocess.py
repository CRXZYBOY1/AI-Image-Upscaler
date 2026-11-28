"""Mode-specific post-processing. Non-destructive: always starts from the
AI output, blends conservative detail from the original where needed."""
from __future__ import annotations

import numpy as np

from app.ai_engine.engine import Mode, UpscaleRequest, UpscaleStats


def _unsharp(img: np.ndarray, amount: float, radius: float = 1.0, threshold: float = 2.0) -> np.ndarray:
    if amount <= 0:
        return img
    import cv2

    blur = cv2.GaussianBlur(img, (0, 0), radius)
    diff = img.astype(np.float32) - blur.astype(np.float32)
    if threshold > 0:
        mask = (np.abs(diff) > threshold).astype(np.float32)
        diff = diff * mask
    return np.clip(img.astype(np.float32) + diff * amount, 0, 255).astype(np.uint8)


def _edge_aware_sharpen(img: np.ndarray, amount: float) -> np.ndarray:
    if amount <= 0:
        return img
    import cv2

    blur = cv2.GaussianBlur(img, (0, 0), 1.2)
    # only boost where local gradient is strong, leaves flat areas alone
    g = cv2.cvtColor(cv2.absdiff(img, blur), cv2.COLOR_RGB2GRAY).astype(np.float32)
    g = g / (g.max() + 1e-6)
    g = np.clip(g * 3.0, 0, 1)[..., None]
    out = img.astype(np.float32) + (img.astype(np.float32) - blur.astype(np.float32)) * amount * g
    return np.clip(out, 0, 255).astype(np.uint8)


def _halo_suppress(img: np.ndarray, amount: float) -> np.ndarray:
    if amount <= 0:
        return img
    import cv2

    # clamp overshoot: pull pixels that overshot local mean back toward it
    mean = cv2.blur(img.astype(np.float32), (5, 5))
    diff = img.astype(np.float32) - mean
    over = np.clip(diff * amount, 0, None) * (diff > 0) + np.clip(diff * amount, None, 0) * (diff < 0)
    return np.clip(img.astype(np.float32) - over, 0, 255).astype(np.uint8)


def _richardson_lucy(img: np.ndarray, iterations: int = 8, sigma: float = 1.0) -> np.ndarray:
    """Deconvolution sharpening on luma only — the print-shop standard.

    Unsharp masking just adds the high-pass back, which fabricates halos.
    Deconvolution instead solves "which sharp image, blurred by a small
    Gaussian, looks like this?" — real detail that was softened by the lens,
    the resize or the AI comes back without ringing around high-contrast
    edges. Chroma is left untouched so colours never fringe.
    """
    if iterations <= 0:
        return img
    import cv2

    ycrcb = cv2.cvtColor(img, cv2.COLOR_RGB2YCrCb)
    y = ycrcb[..., 0].astype(np.float32) / 255.0
    k = cv2.getGaussianKernel(max(3, int(sigma * 4) | 1), sigma)
    psf = (k @ k.T).astype(np.float32)
    psf /= psf.sum()
    psf_flip = psf[::-1, ::-1]
    est = y.copy()
    for _ in range(iterations):
        blurred = cv2.filter2D(est, -1, psf, borderType=cv2.BORDER_REPLICATE)
        relative = y / (blurred + 1e-7)
        est = est * cv2.filter2D(relative, -1, psf_flip, borderType=cv2.BORDER_REPLICATE)
    ycrcb[..., 0] = np.clip(est * 255.0, 0, 255).astype(np.uint8)
    return cv2.cvtColor(ycrcb, cv2.COLOR_YCrCb2RGB)


def _multiscale_unsharp(img: np.ndarray, amount: float, sigmas=(0.6, 1.6, 3.2)) -> np.ndarray:
    """Unsharp at three radii at once: fine lines, mid texture and broad
    structure. A single radius either misses thin strokes or looks crunchy."""
    if amount <= 0:
        return img
    import cv2

    base = img.astype(np.float32)
    out = base.copy()
    weights = (0.5, 0.33, 0.17)
    for s, w in zip(sigmas, weights):
        blur = cv2.GaussianBlur(img, (0, 0), s).astype(np.float32)
        out = out + (base - blur) * amount * w
    return np.clip(out, 0, 255).astype(np.uint8)


def apply_mode(out_rgb: np.ndarray, src_rgb: np.ndarray, req: UpscaleRequest, profile: dict, stats: UpscaleStats) -> np.ndarray:
    mode = req.mode
    if mode is Mode.MAX_QUALITY:
        # sharpest the pipeline can get: deconvolve what the resize softened,
        # then multiscale-unsharp the AI's own detail back in, then clamp any
        # overshoot so high-contrast edges print without ringing
        out = _richardson_lucy(out_rgb, iterations=6, sigma=1.0)
        out = _multiscale_unsharp(out, 0.4)
        out = _halo_suppress(out, 0.35)
    elif mode is Mode.BALANCED:
        out = out_rgb
    elif mode is Mode.FIDELITY:
        # push back toward a clean (non-AI) Lanczos reference where AI diverged
        from app.ai_engine.engine import cv2_resize_to

        ref = cv2_resize_to(src_rgb, out_rgb.shape[1], out_rgb.shape[0])
        keep = 0.35
        out = (out_rgb.astype(np.float32) * (1 - keep) + ref.astype(np.float32) * keep).astype(np.uint8)
        out = _unsharp(out, 0.15)
    elif mode is Mode.PRINT:
        out = _edge_aware_sharpen(out_rgb, 0.5)
        out = _unsharp(out, 0.2, radius=1.5, threshold=4)
    elif mode is Mode.TEXT_LOGO:
        # crisp edges, no added texture: unsharp with threshold on luma
        import cv2

        luma = cv2.cvtColor(out_rgb, cv2.COLOR_RGB2GRAY).astype(np.float32)
        edges = np.abs(cv2.Laplacian(luma, cv2.CV_32F, ksize=3))
        strong = (edges > np.percentile(edges, 92)).astype(np.float32)
        strong = cv2.dilate(strong, np.ones((3, 3), np.uint8))[..., None]
        sharp = _unsharp(out_rgb, 0.8, radius=1.0, threshold=6)
        out = (out_rgb.astype(np.float32) * (1 - strong) + sharp.astype(np.float32) * strong).astype(np.uint8)
    elif mode is Mode.PORTRAIT:
        out = _halo_suppress(out_rgb, 0.5)
        out = _unsharp(out, 0.1, radius=2.0, threshold=6)
    else:
        out = out_rgb
    return out
