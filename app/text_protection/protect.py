"""Text & logo protection.

Detects text/graphic regions and, when the AI result diverges there,
replaces those regions with a non-generative upscale so letterforms,
Thai vowel marks and logo edges survive.
"""
from __future__ import annotations

import numpy as np

from app.ai_engine.engine import UpscaleRequest, UpscaleStats, _GAN_STAIR_MODELS


def _text_mask(rgb: np.ndarray) -> np.ndarray:
    """Binary mask of likely text/graphic pixels (stroke-like high-contrast edges)."""
    import cv2

    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    g = cv2.GaussianBlur(gray, (3, 3), 0)
    edges = cv2.Canny(g, 50, 150)
    # strokes are thin: dilate a little, then keep dense edge clusters
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    dil = cv2.dilate(edges, k, iterations=1)
    # morphological closing joins letter parts into word blobs
    closed = cv2.morphologyEx(dil, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_RECT, (9, 3)))
    return (closed > 0).astype(np.uint8)


def _region_boxes(mask: np.ndarray, min_area: int = 900):
    import cv2

    n, labels, stats, _ = cv2.connectedComponentsWithStats(mask, 8)
    out = []
    for i in range(1, n):
        x, y, w, h, area = stats[i]
        if area >= min_area:
            out.append((int(x), int(y), int(w), int(h), int(area)))
    return out


def protect_text(out_rgb: np.ndarray, src_rgb: np.ndarray, req: UpscaleRequest, stats: UpscaleStats) -> np.ndarray:
    from app.ai_engine.engine import cv2_resize_to

    # The replacement exists because GAN nets invent letterforms. The no-GAN
    # nets (realesrnet / SPAN / NAFNet / animevideov3) do not — and on the
    # letterform bench their lettering measured BOTH crisper (2 px vs 9 px
    # edges) and more faithful (psnr 25.2 vs 22.0) than the plain upscale this
    # function used to paste back. Replacing their lettering only softened the
    # print, so the paste-back now runs for GAN nets only.
    if stats.model_used and stats.model_used not in _GAN_STAIR_MODELS:
        return out_rgb

    sx = out_rgb.shape[1] / src_rgb.shape[1]
    sy = out_rgb.shape[0] / src_rgb.shape[0]

    src_mask = _text_mask(src_rgb)
    if src_mask.sum() < 500:
        return out_rgb

    boxes = _region_boxes(src_mask)
    if not boxes:
        return out_rgb

    out = out_rgb.copy()
    restored = 0
    for (x, y, w, h, _a) in boxes:
        if w < 8 or h < 8:
            continue
        patch = src_rgb[y : y + h, x : x + w]
        if patch.size == 0:
            continue
        ref = cv2_resize_to(patch, max(1, int(w * sx)), max(1, int(h * sy)))
        ox, oy = int(x * sx), int(y * sy)
        ox1, oy1 = min(ox + ref.shape[1], out.shape[1]), min(oy + ref.shape[0], out.shape[0])
        ref = ref[: oy1 - oy, : ox1 - ox]
        if ref.size == 0:
            continue
        # mask restricted to actual text pixels inside the box, scaled to the
        # output region and feathered
        m = src_mask[y : y + h, x : x + w]
        if m.shape[:2] != ref.shape[:2]:
            import cv2

            m = cv2.resize(m, (ref.shape[1], ref.shape[0]), interpolation=cv2.INTER_NEAREST)
        m = _feather(m, 0.25)[..., None]
        region = out[oy:oy1, ox:ox1].astype(np.float32)
        out[oy:oy1, ox:ox1] = np.clip(region * (1 - m) + ref.astype(np.float32) * m, 0, 255).astype(np.uint8)
        restored += 1

    stats.warnings.append(
        f"text/logo protection restored {restored} region(s) using non-generative upscaling"
    )
    return out


def _feather(mask: np.ndarray, amount: float) -> np.ndarray:
    import cv2

    m = mask.astype(np.float32)
    if amount <= 0:
        return m
    r = max(1, int(round(max(m.shape[:2]) * amount * 0.25)))
    soft = cv2.GaussianBlur(m, (0, 0), r / 2.0)
    return np.clip(soft, 0, 1)
