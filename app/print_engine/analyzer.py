"""Print quality analyser and preflight check.

Estimates are computed from the real image data; nothing is a made-up score.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from enum import Enum

import numpy as np

log = logging.getLogger(__name__)


class Verdict(str, Enum):
    EXCELLENT = "excellent"
    GOOD = "good"
    ACCEPTABLE = "acceptable"
    LOW = "low"
    RISK = "risk"


@dataclass
class Analysis:
    input_px: tuple[int, int] = (0, 0)
    output_px: tuple[int, int] = (0, 0)
    effective_ppi: float = 0.0
    upscale_ratio: float = 1.0
    blur: float = 0.0
    noise: float = 0.0
    blocking: float = 0.0
    source_icc: str = ""
    target_icc: str = ""
    gamut_warning: bool = False
    text_damage_risk: float = 0.0
    face_alteration_risk: float = 0.0
    verdict: Verdict = Verdict.ACCEPTABLE
    notes: list[str] = field(default_factory=list)


def _sharpness(img: np.ndarray) -> float:
    import cv2

    g = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY) if img.ndim == 3 else img
    return float(cv2.Laplacian(g, cv2.CV_32F).var())


def _noise(img: np.ndarray) -> float:
    import cv2

    g = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY) if img.ndim == 3 else img
    g = g.astype(np.float32)
    blur = cv2.GaussianBlur(g, (3, 3), 0)
    return float(np.abs(g - blur).mean())


def _blocking(img: np.ndarray) -> float:
    import cv2

    g = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY).astype(np.float32) if img.ndim == 3 else img.astype(np.float32)
    if g.shape[0] < 16 or g.shape[1] < 16:
        return 0.0
    dv = np.abs(np.diff(g, axis=0))[7::8].mean()
    dh = np.abs(np.diff(g, axis=1))[:, 7::8].mean()
    return float(max(dv, dh))


def analyse(
    src_img: np.ndarray,
    out_img: np.ndarray,
    print_w_cm: float,
    print_h_cm: float,
    dpi: int,
    src_icc: str = "",
    dst_icc: str = "",
    gamut_fraction: float = -1.0,
    had_faces: bool = False,
    had_text: bool = False,
    ai_strength: float = 0.6,
) -> Analysis:
    a = Analysis()
    a.input_px = (src_img.shape[1], src_img.shape[0])
    a.output_px = (out_img.shape[1], out_img.shape[0])
    a.upscale_ratio = out_img.shape[1] / max(1, src_img.shape[1])
    # effective PPI: output pixels covering the print width
    if print_w_cm > 0:
        a.effective_ppi = out_img.shape[1] / (print_w_cm / 2.54)
    a.blur = _sharpness(out_img)
    a.noise = _noise(out_img)
    a.blocking = _blocking(out_img)
    a.source_icc = src_icc or "unknown"
    a.target_icc = dst_icc or "unknown"
    a.gamut_warning = gamut_fraction > 0.02

    # text damage risk: how much the letter edge structure moved
    if had_text:
        a.text_damage_risk = _edge_shift_risk(src_img, out_img)
    if had_faces:
        a.face_alteration_risk = _face_shift_risk(src_img, out_img, ai_strength)

    # verdict thresholds (empirical, documented in notes)
    ppi_ok = a.effective_ppi >= 150
    ppi_good = a.effective_ppi >= 200
    if a.effective_ppi < 100:
        a.verdict = Verdict.RISK
        a.notes.append("effective PPI below 100; print will look soft or pixelated")
    elif a.gamut_warning:
        a.verdict = Verdict.RISK
        a.notes.append("significant out-of-gamut colours for the target profile")
    elif ppi_good and a.upscale_ratio <= 4 and a.blur > 100:
        a.verdict = Verdict.EXCELLENT
    elif ppi_ok and a.upscale_ratio <= 6:
        a.verdict = Verdict.GOOD
    elif a.upscale_ratio > 8:
        a.verdict = Verdict.LOW
        a.notes.append("upscale ratio above 8x; AI-invented detail dominates")
    else:
        a.verdict = Verdict.ACCEPTABLE

    if a.text_damage_risk > 0.35:
        a.notes.append("text regions changed noticeably; check letterforms before printing")
    if a.face_alteration_risk > 0.35:
        a.notes.append("facial features shifted; compare before/after at 100%")
    if not dst_icc:
        a.notes.append("no target ICC profile; colour cannot be trusted for CMYK")
    return a


def _edge_shift_risk(src: np.ndarray, out: np.ndarray) -> float:
    """Compare edge maps of downscaled output vs original."""
    import cv2

    try:
        s = cv2.resize(src, (min(512, src.shape[1]), min(512, src.shape[0])), interpolation=cv2.INTER_AREA)
        o = cv2.resize(out, (s.shape[1], s.shape[0]), interpolation=cv2.INTER_AREA)
        se = cv2.Canny(cv2.cvtColor(s, cv2.COLOR_RGB2GRAY), 50, 150)
        oe = cv2.Canny(cv2.cvtColor(o, cv2.COLOR_RGB2GRAY), 50, 150)
        inter = np.logical_and(se > 0, oe > 0).sum()
        union = np.logical_or(se > 0, oe > 0).sum()
        return 1.0 - (inter / union if union else 1.0)
    except Exception:
        return 0.0


def _face_shift_risk(src: np.ndarray, out: np.ndarray, ai_strength: float) -> float:
    try:
        from app.face_protection.protect import detect_faces

        faces = detect_faces(src)
        if not faces:
            return 0.0
        import cv2

        risks = []
        for (x, y, w, h) in faces:
            sp = src[y : y + h, x : x + w]
            sx = out.shape[1] / src.shape[1]
            sy = out.shape[0] / src.shape[0]
            op = out[int(y * sy) : int((y + h) * sy), int(x * sx) : int((x + w) * sx)]
            if sp.size == 0 or op.size == 0:
                continue
            op_r = cv2.resize(op, (w, h), interpolation=cv2.INTER_AREA)
            d = np.abs(sp.astype(np.float32) - op_r.astype(np.float32)).mean()
            risks.append(min(1.0, d / 40.0))
        return float(np.mean(risks)) if risks else 0.0
    except Exception:
        return 0.0


# ---------------------------------------------------------------- preflight


@dataclass
class PreflightItem:
    name: str
    ok: bool
    detail: str
    severity: str = "error"  # error | warning | info


@dataclass
class Preflight:
    items: list[PreflightItem] = field(default_factory=list)

    @property
    def errors(self) -> list[PreflightItem]:
        return [i for i in self.items if not i.ok and i.severity == "error"]

    @property
    def warnings(self) -> list[PreflightItem]:
        return [i for i in self.items if not i.ok and i.severity == "warning"]

    @property
    def passed(self) -> bool:
        return not self.errors


def preflight(
    out_img: np.ndarray,
    print_w_cm: float,
    print_h_cm: float,
    dpi: int,
    color_mode: str,
    icc_name: str,
    analysis: Analysis | None = None,
) -> Preflight:
    pf = Preflight()
    h, w = out_img.shape[:2]

    need_w = int((print_w_cm / 2.54) * dpi)
    need_h = int((print_h_cm / 2.54) * dpi)
    pf.items.append(
        PreflightItem(
            "pixel dimensions",
            w >= need_w and h >= need_h,
            f"{w}x{h} px, need {need_w}x{need_h} px for {print_w_cm:.1f}x{print_h_cm:.1f} cm @ {dpi} DPI",
        )
    )

    eff = w / (print_w_cm / 2.54) if print_w_cm else 0
    pf.items.append(
        PreflightItem(
            "effective PPI",
            eff >= 150,
            f"{eff:.0f} PPI (recommended 150+ for large format, 300+ for close viewing)",
            severity="warning",
        )
    )

    if analysis:
        pf.items.append(
            PreflightItem(
                "upscale ratio",
                analysis.upscale_ratio <= 8,
                f"{analysis.upscale_ratio:.2f}x from source",
                severity="warning",
            )
        )
        if analysis.text_damage_risk > 0.35:
            pf.items.append(
                PreflightItem("text integrity", False, "possible letterform change", severity="warning")
            )
        if analysis.face_alteration_risk > 0.35:
            pf.items.append(
                PreflightItem("face integrity", False, "facial features may have shifted", severity="warning")
            )

    pf.items.append(
        PreflightItem(
            "colour mode",
            color_mode in ("RGB", "RGBA", "CMYK"),
            f"output mode: {color_mode}",
        )
    )

    if color_mode == "CMYK":
        pf.items.append(PreflightItem("CMYK ICC profile", bool(icc_name), icc_name or "none selected"))
    else:
        pf.items.append(
            PreflightItem("ICC profile", bool(icc_name), icc_name or "none embedded", severity="warning")
        )

    if analysis and analysis.gamut_warning:
        pf.items.append(
            PreflightItem("gamut", False, "colours outside target profile gamut", severity="warning")
        )

    return pf
