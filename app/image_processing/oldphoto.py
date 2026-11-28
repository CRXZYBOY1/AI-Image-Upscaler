"""Old-photo restoration (ภาพเก่า): faded/sepia colour recovery and light dust
/ scratch removal.

Both passes are deterministic — no new model, no download, no hallucination —
so an old family photo can be cleaned and printed without risking invented
detail. Heavy, deep scratches need a restoration net; those are out of scope
here (see the old-photo mode notes).
"""
from __future__ import annotations

import numpy as np


def restore_color(img, amount: float = 1.0):
    """Recover a faded / sepia print.

    1. per-channel percentile stretch — paper yellow pushes blue down and red
       up, so stretching each channel independently removes the cast;
    2. residual grey-world white balance for what the stretch left over;
    3. saturation recovery, scaled by how washed-out the print actually is.

    amount blends the whole correction back over the original (0 = untouched).
    """
    import cv2

    amount = float(min(1.0, max(0.0, amount)))
    if img is None or amount <= 0:
        return img
    f = img.astype(np.float32)
    out = np.empty_like(f)
    for c in range(3):
        lo, hi = np.percentile(f[..., c], (1.0, 99.0))
        if hi - lo < 1e-3:
            lo, hi = 0.0, 255.0
        out[..., c] = np.clip((f[..., c] - lo) * (255.0 / (hi - lo)), 0, 255)
    means = out.reshape(-1, 3).mean(axis=0)
    grey = float(means.mean())
    for c in range(3):
        out[..., c] *= grey / max(float(means[c]), 1e-3)
    out = np.clip(out, 0, 255)
    # the per-channel stretch brightens as it neutralises; pull the average
    # luminance back to where it was so a faded print doesn't come out blown
    y0 = float((0.299 * f[..., 0] + 0.587 * f[..., 1] + 0.114 * f[..., 2]).mean())
    y1 = float((0.299 * out[..., 0] + 0.587 * out[..., 1] + 0.114 * out[..., 2]).mean())
    if y1 > 1e-3:
        out *= min(2.0, max(0.5, y0 / y1))

    # saturation recovery — but ONLY when there is real (washed-out) colour to
    # recover. A uniform sepia print has no colour left to lift; boosting it
    # just amplifies the brown cast into a fake pink.
    hsv = cv2.cvtColor(np.clip(out, 0, 255).astype(np.uint8), cv2.COLOR_RGB2HSV).astype(np.float32)
    hue, sat = hsv[..., 0], hsv[..., 1]
    coloured = sat > 30
    warm = (
        float((((hue <= 40) | (hue >= 160)) & coloured).sum() / max(1, int(coloured.sum())))
        if coloured.any()
        else 0.0
    )
    if warm < 0.7:
        mean_sat = float(sat.mean())
        # a washed-out print (sat ~30) gets a strong lift, a healthy one
        # (sat 110+) nearly none
        gain = 1.0 + 0.55 * (1.0 - min(mean_sat / 110.0, 1.0))
        hsv[..., 1] = np.clip(sat * gain, 0, 255)
        out = cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2RGB).astype(np.float32)

    return np.clip(img.astype(np.float32) * (1.0 - amount) + out * amount, 0, 255).astype(np.uint8)


def remove_dust(img, amount: float = 0.6, max_blob: int = 260):
    """Specks, dust and thin scratches via morphological top/bottom-hat.

    Structures that stick out as *thin* bright or dark shapes get inpainted;
    wide features (faces, lettering, real detail) are deliberately spared by
    dropping large connected blobs from the mask. amount raises the threshold
    (higher = more aggressive but never structural).
    """
    import cv2

    amount = float(min(1.0, max(0.0, amount)))
    if img is None or amount <= 0:
        return img
    g = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)
    # Median-residual detection: a median filter preserves real picture
    # structure (edges, lettering) but erases whatever is thinner than its
    # window — specks and 1-px scratches survive only in the residual, which
    # is exactly the defect mask. Morphological hats were tried first and
    # fired on the picture's own outlines too.
    med = cv2.medianBlur(g, 5)
    res = np.abs(g.astype(np.float32) - med.astype(np.float32))
    # MAD-based threshold: the picture's own grain sets the scale, so a grainy
    # old print does not flood the mask and a clean one stays untouched
    sigma = 1.4826 * float(np.median(res)) + 1e-3
    thr = max(8.0, (4.5 - 2.0 * amount) * sigma)
    mask = (res > thr).astype(np.uint8)
    if not mask.any():
        return img
    # keep only thin/small defects. Thinness must not use the bounding box: a
    # 47-px diagonal scratch boxes 14 px tall and would be thrown away whole
    # (measured). Distance transform gives the real thickness in any direction.
    n, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    keep = np.zeros_like(mask)
    for i in range(1, n):
        if stats[i, cv2.CC_STAT_AREA] > max_blob:
            continue
        comp = (labels == i).astype(np.uint8)
        dt = cv2.distanceTransform(comp, cv2.DIST_L2, 3)
        if float(dt.max()) <= 3.0:  # thicker than ~6 px anywhere -> real detail
            keep[labels == i] = 1
    if not keep.any():
        return img
    keep = cv2.dilate(keep, np.ones((3, 3), np.uint8), iterations=1)
    return cv2.inpaint(img, keep * 255, 3, cv2.INPAINT_TELEA)


def sepia_score(img) -> float:
    """How much this looks like an aged (sepia / brown-toned) print.

    The signature is a strong warm cast (red well above blue) carried by
    *most of the picture*, not a washed-out look: an aged print is genuinely
    warm-hued almost everywhere, while a modern photos with a warm subject
    still keeps other hues and neutrals. Used to suggest the ภาพเก่า mode.
    """
    import cv2

    small = img
    h, w = img.shape[:2]
    if max(h, w) > 512:
        s = 512 / max(h, w)
        small = cv2.resize(img, (max(1, int(w * s)), max(1, int(h * s))), interpolation=cv2.INTER_AREA)
    means = small.reshape(-1, 3).mean(axis=0)
    cast = float(means[0] / max(float(means[2]), 1.0))  # R over B
    if cast < 1.15:
        return 0.0
    hsv = cv2.cvtColor(small, cv2.COLOR_RGB2HSV)
    hue, sat = hsv[..., 0], hsv[..., 1]
    coloured = sat > 30
    if not coloured.any():
        return 0.0
    # OpenCV hue is 0-179; orange/sepia sits at 0-40 (and wraps in at 160+)
    warm = float((((hue <= 40) | (hue >= 160)) & coloured).sum() / max(1, int(coloured.sum())))
    neutrals = float((~coloured).mean())
    if warm < 0.6 and neutrals < 0.25:
        return 0.0
    strength = min(1.0, (cast - 1.15) / 0.25)
    return float(strength * max(warm, neutrals))
