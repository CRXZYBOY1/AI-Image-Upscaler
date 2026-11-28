"""Face handling, two modes chosen by the face toggle:

assist (on):  CodeFormer restores each face (eyes, skin, hairline) and the
              result is blended back with a feathered mask - fidelity tied
              to the identity_protection setting.
keep (off):   never generates faces. Blends the original (upscaled
              non-generatively) back over the AI result inside the face box,
              so identity, skin tone and structure stay anchored to the source.
"""
from __future__ import annotations

import logging

import numpy as np

from app.ai_engine.engine import UpscaleRequest, UpscaleStats

log = logging.getLogger(__name__)

_CASCADE = None
_CASCADE_TRIED = False


def _detector():
    global _CASCADE, _CASCADE_TRIED
    if _CASCADE_TRIED:
        return _CASCADE
    _CASCADE_TRIED = True
    try:
        import cv2
        import os

        path = os.path.join(cv2.data.haarcascades, "haarcascade_frontalface_default.xml")
        if os.path.exists(path):
            _CASCADE = cv2.CascadeClassifier(path)
    except Exception:
        _CASCADE = None
    return _CASCADE


def detect_faces(rgb: np.ndarray) -> list[tuple[int, int, int, int]]:
    """Return list of (x, y, w, h) in source pixel coordinates."""
    det = _detector()
    if det is None or det.empty():
        return []
    import cv2

    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    gray = cv2.equalizeHist(gray)
    faces = det.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=6, minSize=(48, 48))
    return [tuple(int(v) for v in f) for f in faces]


def _detail_score(patch: np.ndarray) -> float:
    """Laplacian variance: is there enough real detail to preserve?"""
    import cv2

    g = cv2.cvtColor(patch, cv2.COLOR_RGB2GRAY) if patch.ndim == 3 else patch
    return float(cv2.Laplacian(g, cv2.CV_64F).var())


def protect_faces(out_rgb: np.ndarray, src_rgb: np.ndarray, req: UpscaleRequest, stats: UpscaleStats) -> np.ndarray:
    """Face handling, two modes chosen by the face toggle:

    assist (toggle on):  CodeFormer restores each face; fidelity is driven by
                         identity_protection (higher = stays closer to source).
    keep (toggle off):   the face region is replaced by a plain non-generative
                         upscale - the AI never alters it at all.
    """
    faces = _detect(src_rgb, stats)
    if not faces:
        return out_rgb  # silent: nothing face-like in the image

    assist = bool(getattr(req, "face_protection", False))
    if assist:
        return _restore_faces(out_rgb, src_rgb, faces, req, stats)

    from app.ai_engine.engine import cv2_resize_to

    sx = out_rgb.shape[1] / src_rgb.shape[1]
    sy = out_rgb.shape[0] / src_rgb.shape[0]
    out = out_rgb.copy()
    touched = 0

    for (x, y, w, h) in faces:
        patch = src_rgb[y : y + h, x : x + w]
        if patch.size == 0:
            continue
        score = _detail_score(patch)
        # conservative reference: plain Lanczos, never generative
        ref = cv2_resize_to(patch, max(1, int(w * sx)), max(1, int(h * sy)))
        ox, oy = int(x * sx), int(y * sy)
        ox1, oy1 = min(ox + ref.shape[1], out.shape[1]), min(oy + ref.shape[0], out.shape[0])
        ref = ref[: oy1 - oy, : ox1 - ox]
        if ref.size == 0:
            continue
        # feathered elliptical mask so the seam is invisible
        mask = _ellipse_mask(ref.shape[:2], feather=0.18)
        region = out[oy:oy1, ox:ox1].astype(np.float32)
        out[oy:oy1, ox:ox1] = np.clip(
            region * (1 - mask) + ref.astype(np.float32) * mask, 0, 255
        ).astype(np.uint8)
        touched += 1

    if touched:
        stats.warnings.append(f"faces kept 100% original — AI skipped there ({touched})")
    return out


def _detect(src_rgb: np.ndarray, stats: UpscaleStats) -> list[tuple[int, int, int, int]]:
    """YuNet first (accurate, ONNX bundled); Haar cascade as fallback."""
    try:
        from app.ai_engine.face_restore import detect_faces_yunet

        faces = detect_faces_yunet(src_rgb)
        if faces or not _haar_available():
            return faces
    except Exception as e:
        log.warning("YuNet failed (%s); falling back to Haar", e)
    return detect_faces(src_rgb)


def _restore_faces(out_rgb, src_rgb, faces, req: UpscaleRequest, stats: UpscaleStats):
    """CodeFormer pass: restore each detected face on the upscaled canvas."""
    from app.ai_engine.face_restore import (  # heavy import kept lazy
        _get_model,
        ellipse_mask,
        restore_face_patch,
    )
    from app.ai_engine.engine import cv2_resize_to

    device = "cuda:0" if _cuda_ok() else "cpu"
    try:
        _get_model(device)  # preload once; fail fast with a clear warning
    except Exception as e:
        stats.warnings.append(f"face model unavailable ({e}); falling back to face protection")
        req.face_protection = False
        return protect_faces(out_rgb, src_rgb, req, stats)

    sx = out_rgb.shape[1] / src_rgb.shape[1]
    sy = out_rgb.shape[0] / src_rgb.shape[0]
    out = out_rgb.copy()
    # identity_protection 0..1 -> CodeFormer fidelity w (same scale 0..1):
    # w=0 restores hardest, w=1 keeps the source face untouched. Mapped 1:1 so
    # the mid point lands on CodeFormer's own balanced 0.5 rather than the
    # fidelity-biased 0.7 the old +0.2 offset produced.
    w_fid = float(np.clip(getattr(req, "identity_protection", 0.5), 0.05, 1.0))
    touched = 0

    for (x, y, w, h) in faces:
        # pad 35% so hair/chin/ears get enough context for the 512 crop
        pw, ph = int(w * 0.35), int(h * 0.35)
        sx0, sy0 = max(0, x - pw), max(0, y - ph)
        sx1 = min(src_rgb.shape[1], x + w + pw)
        sy1 = min(src_rgb.shape[0], y + h + ph)
        ox0, oy0 = int(sx0 * sx), int(sy0 * sy)
        ox1, oy1 = min(int(sx1 * sx), out.shape[1]), min(int(sy1 * sy), out.shape[0])
        if ox1 - ox0 < 32 or oy1 - oy0 < 32:
            continue
        patch = out[oy0:oy1, ox0:ox1]
        try:
            fixed = restore_face_patch(patch, fidelity=w_fid, device=device)
        except Exception as e:
            log.warning("face restore failed on one face: %s", e)
            stats.warnings.append("face restore failed on one face; kept the AI result there")
            continue
        mask = ellipse_mask(patch.shape[:2], feather=0.18)
        blended = patch.astype(np.float32) * (1 - mask) + fixed.astype(np.float32) * mask
        out[oy0:oy1, ox0:ox1] = np.clip(blended, 0, 255).astype(np.uint8)
        touched += 1

    if touched:
        stats.warnings.append(f"faces restored by CodeFormer ({touched})")
    return out


def _cuda_ok() -> bool:
    try:
        import torch

        return torch.cuda.is_available()
    except Exception:
        return False


def _haar_available() -> bool:
    det = _detector()
    return det is not None and not det.empty()


def _ellipse_mask(shape, feather: float = 0.15) -> np.ndarray:
    h, w = shape[:2]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    nx = (xx - w / 2) / (w / 2)
    ny = (yy - h / 2) / (h / 2)
    d = np.sqrt(nx**2 + ny**2)
    inner = 1.0 - feather
    m = np.clip((1.0 - d) / max(1e-6, (1.0 - inner)), 0, 1)
    return (m[..., None]).astype(np.float32)
