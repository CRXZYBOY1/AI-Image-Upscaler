"""Job presets: one choice, everything else derived.

The shop workflow is "this is a sign" / "this is a photo" — not "tune 12
sliders". A preset resolves the print target, mode, protections and
enhancement in one place, and the result is shown to the user so nothing
is hidden.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from app.ai_engine.engine import Mode
from app.image_processing.enhance import EnhanceParams
from app.print_engine.sizes import FitMode


@dataclass(frozen=True)
class Preset:
    key: str
    i18n: str
    desc_i18n: str
    emoji: str
    mode: Mode
    model_hint: str = "auto"  # catalog key or "auto"
    face_protection: bool = False
    face_enhance: float = 0.0
    identity_protection: float = 0.5
    text_protection: bool = False
    ai_strength: float = 0.6
    sharpen: float = 0.0
    denoise: float = 0.0
    deblur: float = 0.0
    edge_enhance: float = 0.0
    anti_alias: float = 0.0
    skin_protect: float = 0.5
    chroma_denoise: float = 0.0
    jpeg_fix: float = 0.0
    # คมรอบสุดท้าย: one last DPI-scaled unsharp after the print-size resize
    output_sharpen: float = 0.0
    # ภาพเก่า: faded-colour recovery + dust/scratch removal (deterministic)
    color_restore: float = 0.0
    dust_removal: float = 0.0
    dpi: int = 300
    color_mode: str = "RGB"  # RGB | RGBA | CMYK
    fit: FitMode = FitMode.FIT
    bleed_mm: float = 0.0
    export_format: str = "png"  # png | tiff | pdf
    noise: str = "light"  # none | light | medium | heavy | max
    notes: tuple[str, ...] = field(default_factory=tuple)


PRESETS: tuple[Preset, ...] = (
    Preset(
        key="photo",
        i18n="quick_photo",
        desc_i18n="pd_photo",
        emoji="📷",
        mode=Mode.BALANCED,
        ai_strength=0.8,
        # x1.5 of the old calibration, measured with the fused luma session:
        # +41% Laplacian at the SAME edge width (6.50 px) and the SAME halo
        # (1.9%) — the session holds the glow down, so the finishing stack can
        # push harder than the old halo-limited amounts. psnr -0.8 = the
        # "processed" look trade-off, eyeballed acceptable on shop work.
        sharpen=0.53,
        denoise=0.12,
        deblur=0.2,
        edge_enhance=0.38,
        skin_protect=0.5,
        chroma_denoise=0.2,
        jpeg_fix=0.25,
        output_sharpen=0.53,
        dpi=300,
        color_mode="CMYK",
        fit=FitMode.FIT,
        export_format="tiff",
        noise="light",
    ),
    Preset(
        key="sign",
        i18n="quick_sign",
        desc_i18n="pd_sign",
        emoji="📢",
        mode=Mode.PRINT,
        identity_protection=0.6,
        text_protection=True,
        ai_strength=1.0,
        sharpen=0.4,
        denoise=0.1,
        edge_enhance=0.35,
        chroma_denoise=0.15,
        jpeg_fix=0.25,
        # GAN nets re-create the source's aliased diagonals as stair steps
        # (ขอบแตก); the pipeline only applies this AA when a GAN model runs,
        # so text jobs on the no-GAN net keep their crisp letterforms.
        anti_alias=0.5,
        output_sharpen=0.4,
        dpi=300,
        color_mode="CMYK",
        fit=FitMode.FILL,
        bleed_mm=3.0,
        export_format="pdf",
        noise="light",
        notes=("text_protection", "no_icc_warning"),
    ),
    Preset(
        key="sign_max",
        i18n="quick_sign_max",
        desc_i18n="pd_sign_max",
        emoji="🔥",
        mode=Mode.PRINT,
        model_hint="swinir-realsr-x4",
        identity_protection=0.6,
        text_protection=True,
        ai_strength=1.0,
        sharpen=0.35,
        denoise=0.08,
        edge_enhance=0.3,
        # SwinIR is a GAN: on flat artwork it reproduces the source's aliased
        # diagonals as crisp stair steps ("ขอบแตก"). The AA pass runs last
        # (after sharpen) and snaps those steps flat without costing the
        # sharpness the mode exists for.
        anti_alias=0.5,
        chroma_denoise=0.15,
        jpeg_fix=0.25,
        output_sharpen=0.4,
        dpi=300,
        color_mode="CMYK",
        fit=FitMode.FILL,
        bleed_mm=3.0,
        export_format="pdf",
        noise="light",
        notes=("text_protection", "no_icc_warning"),
    ),
    Preset(
        key="old_photo",
        i18n="quick_old_photo",
        desc_i18n="pd_old_photo",
        emoji="🕰️",
        mode=Mode.BALANCED,
        face_protection=True,
        identity_protection=0.5,
        ai_strength=0.8,
        sharpen=0.3,
        # a stretched old print amplifies its own grain — smooth a little more
        denoise=0.22,
        deblur=0.15,
        edge_enhance=0.2,
        chroma_denoise=0.25,
        jpeg_fix=0.3,
        output_sharpen=0.3,
        # the two restoration passes that make an old print printable again
        color_restore=1.0,
        dust_removal=0.6,
        dpi=300,
        color_mode="CMYK",
        fit=FitMode.FIT,
        export_format="tiff",
        noise="light",
        notes=("text_protection",),
    ),
    Preset(
        key="sticker",
        i18n="quick_sticker",
        desc_i18n="pd_sticker",
        emoji="🏷️",
        mode=Mode.TEXT_LOGO,
        model_hint="realesrnet-x4plus",
        text_protection=True,
        ai_strength=0.75,
        sharpen=0.4,
        edge_enhance=0.5,
        skin_protect=0.0,
        output_sharpen=0.3,
        dpi=300,
        color_mode="CMYK",
        fit=FitMode.FILL,
        export_format="pdf",
        noise="none",
        notes=("text_protection",),
    ),
)

BY_KEY = {p.key: p for p in PRESETS}

NOISE_LEVELS: dict[str, float] = {
    "none": 0.0,
    "light": 0.15,
    "medium": 0.3,
    "heavy": 0.5,
    "max": 0.7,
}


def auto_factor(src_w: int, src_h: int, target_w_px: int, target_h_px: int) -> float:
    """Upscale factor that fills the target, clamped to what the source
    supports (never beyond 6x, where AI detail dominates)."""
    if not target_w_px or not target_h_px:
        return 2.0
    fx = target_w_px / max(1, src_w)
    fy = target_h_px / max(1, src_h)
    need = max(fx, fy)
    if need <= 1.05:
        return 1.0  # enhance in place
    return round(min(need, 6.0), 2)


def auto_upscale_target(
    src_w: int, src_h: int, print_w_cm: float, print_h_cm: float, dpi: int
) -> tuple[int, int]:
    """Pixel dimensions for the print size, but never more than 6x the source."""
    from app.print_engine.sizes import cm_to_px

    want_w = cm_to_px(print_w_cm, dpi)
    want_h = cm_to_px(print_h_cm, dpi)
    fx = want_w / max(1, src_w)
    fy = want_h / max(1, src_h)
    scale = min(fx, fy, 6.0)
    if scale < 1.0:
        scale = 1.0
    return max(1, int(round(src_w * scale))), max(1, int(round(src_h * scale)))


def prefill_print_target(
    src_w: int, src_h: int, src_dpi: float = 0.0
) -> tuple[float, float, int]:
    """First print target after loading an image.

    Uses the file's own embedded DPI, so a 150 DPI photo stays 150 DPI at its
    true physical size and a 300 DPI sticker stays 300. The old prefill
    ignored the embedded DPI (assumed 150 everywhere) and rounded cm to whole
    numbers — 128 px became "2.0 cm", which the exact-size export contract
    then honestly reported as 162.6 DPI: same pixels, "changed" DPI. Files
    with no usable DPI keep the shop default (150 DPI viewing distance).
    """
    from app.core.constants import DPI_CHOICES

    assume = float(src_dpi) if src_dpi and src_dpi >= 10 else 150.0
    dpi = min(DPI_CHOICES, key=lambda c: abs(c - assume))
    cm_w = max(0.1, round(src_w / assume * 2.54, 2))
    cm_h = max(0.1, round(src_h / assume * 2.54, 2))
    return cm_w, cm_h, dpi


def print_output_preview(
    src_w: int, src_h: int, print_w_cm: float, print_h_cm: float, dpi: int
) -> tuple[int, int, float]:
    """What the exported file will honestly contain for an auto-scale job:
    the pixels the pipeline will hold, and the resolution metadata export
    will write so the file measures exactly print_w_cm x print_h_cm.

    PNG/TIFF physical size = pixels / DPI, so export never resamples the
    result; it writes the effective DPI instead (exporter._resolve_print_dpi).
    The pixels here are what auto_upscale_target will produce — the requested
    cm_to_px count is only reached when the source can supply it (1x..6x):

      128x128 source, 2x2 cm @ 150 DPI  ->  (128, 128, ~162.6)  [in place]
      128x128 source, 2x2 cm @ 600 DPI  ->  (128, 128, ~162.6)  [clamped]
      800x600 source, 300x120 cm sheet  ->  (4800, 3600, ~40.6) [6x cap]

    In every case the saved file measures exactly the cm the user typed.
    """
    clw, clh = auto_upscale_target(src_w, src_h, print_w_cm, print_h_cm, dpi)
    inch_w, inch_h = print_w_cm / 2.54, print_h_cm / 2.54
    eff = min(clw / inch_w, clh / inch_h) if inch_w > 0 and inch_h > 0 else float(dpi)
    return clw, clh, eff


def effective_dpi_for(src_w: int, print_w_cm: float, out_w: int) -> float:
    """DPI the output will actually achieve at the print size."""
    if print_w_cm <= 0:
        return 0.0
    return out_w / (print_w_cm / 2.54)


def suggest_dpi(out_w: int, print_w_cm: float) -> int:
    """Pick a DPI from the standard list that the pixels can honestly support."""
    from app.core.constants import DPI_CHOICES

    best = DPI_CHOICES[0]
    for dpi in DPI_CHOICES:
        if effective_dpi_for(src_w=0, print_w_cm=print_w_cm, out_w=out_w) >= dpi * 0.95:
            best = dpi
    return best


def enhance_params(p: Preset) -> EnhanceParams:
    return EnhanceParams(
        sharpen=p.sharpen,
        denoise=p.denoise,
        deblur=p.deblur,
        edge_enhance=p.edge_enhance,
        skin_protect=p.skin_protect,
        chroma_denoise=p.chroma_denoise,
        jpeg_fix=p.jpeg_fix,
        texture_preserve=0.5,
        anti_alias=p.anti_alias,
        halo_suppress=0.0,
        banding_reduce=0.0,
        output_sharpen=p.output_sharpen,
        output_dpi=0.0,  # start_upscale fills the real print DPI in
        color_restore=p.color_restore,
        dust_removal=p.dust_removal,
    )
