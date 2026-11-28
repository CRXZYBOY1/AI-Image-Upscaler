"""Shared application state: loaded image, current settings, results."""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from app.ai_engine.engine import Mode, UpscaleRequest, UpscaleStats
from app.core.hardware import detect
from app.core.settings import Settings
from app.image_processing.enhance import EnhanceParams
from app.model_manager.manager import ModelManager
from app.print_engine.sizes import FitMode, Unit

log = logging.getLogger(__name__)


@dataclass
class ImageDoc:
    path: str = ""
    name: str = ""
    original: np.ndarray | None = None  # untouched source
    result: np.ndarray | None = None  # current output
    upscaled: np.ndarray | None = None  # pristine post-upscale (before enhance)
    preview: np.ndarray | None = None  # cheap preview of result (for canvas)
    soft_proof: np.ndarray | None = None
    cmyk: np.ndarray | None = None
    src_icc_name: str = ""
    src_dpi: float = 0.0  # DPI embedded in the source file (0 = none)
    stats: UpscaleStats = field(default_factory=UpscaleStats)

    @property
    def has_image(self) -> bool:
        return self.original is not None


class AppState:
    """Single source of truth the UI reads and the workers write."""

    def __init__(self):
        self.settings = Settings.load()
        self.doc = ImageDoc()
        self.model_manager = ModelManager(self.settings.model_dir())
        self.resources = detect()
        self.busy = False
        self.last_export_report = None
        self.last_analysis = None
        self.print_target = None  # PrintTarget
        self.fit_mode = FitMode.FIT
        self.bleed_mm = 3.0
        self.safe_margin_mm = 5.0

    # ---------- language ----------
    def set_language(self, lang: str):
        self.settings.language = lang
        from app.core.i18n import set_language

        set_language(lang)

    # ---------- loading ----------
    def load_image(self, path: str) -> tuple[bool, str]:
        from PIL import Image

        try:
            with Image.open(path) as im:
                # respect the camera's rotation tag — phone photos otherwise
                # come in sideways and get printed sideways
                try:
                    from PIL import ImageOps

                    rotated = ImageOps.exif_transpose(im)
                    if rotated is not None:
                        im = rotated
                except Exception:
                    pass
                im.load()
                self.doc.src_icc_name = _icc_name(im)
                # the file's own DPI decides its true physical size — a
                # 300 DPI sticker must not be re-interpreted as 150 DPI
                try:
                    _d = im.info.get("dpi") or (0, 0)
                    src_dpi = float(_d[0] or 0)
                except Exception:
                    src_dpi = 0.0
                if not (1 < src_dpi < 20000):
                    src_dpi = 0.0
                if im.mode in ("RGBA", "LA", "PA"):
                    arr = np.asarray(im.convert("RGBA"))
                elif im.mode == "P" and "transparency" in im.info:
                    arr = np.asarray(im.convert("RGBA"))
                elif im.mode == "L":
                    arr = np.asarray(im.convert("RGB"))
                elif im.mode == "CMYK":
                    # convert to RGB for display; CMYK export handled separately
                    from app.color_management.icc import _space_of  # noqa: F401

                    arr = np.asarray(im.convert("RGB"))
                    self.doc.src_icc_name += " (CMYK source, shown as RGB)"
                else:
                    arr = np.asarray(im.convert("RGB"))
        except Exception as e:
            log.exception("load failed")
            return False, f"{type(e).__name__}: {e}"
        if arr.size == 0:
            return False, "image is empty"
        self.doc = ImageDoc(
            path=str(path),
            name=Path(path).name,
            original=arr,
            result=arr.copy(),
            src_icc_name=self.doc.src_icc_name,
            src_dpi=src_dpi,
        )
        return True, ""

    def close_image(self):
        self.doc = ImageDoc()

    # ---------- request building ----------
    def build_request(
        self,
        mode: Mode,
        model_key: str,
        factor: float,
        target_w: int = 0,
        target_h: int = 0,
    ) -> UpscaleRequest:
        s = self.settings
        device = s.device
        if device == "auto":
            device = "cuda" if self.resources.cuda_available else "cpu"
        # MAX_QUALITY promises the best the AI can do — blending in 40% of the
        # plain upscale there would soften exactly the detail the mode exists
        # for (measured: the 0.6 blend costs ~28% of edge energy).
        ai_strength = 1.0 if mode is Mode.MAX_QUALITY else s.ai_strength
        return UpscaleRequest(
            factor=factor,
            target_width=target_w,
            target_height=target_h,
            mode=mode,
            model_key=model_key,
            ai_strength=ai_strength,
            face_protection=s.face_protection,
            face_enhance=s.face_enhance_strength,
            identity_protection=s.face_enhance_strength,
            text_protection=s.text_protection,
            tile_size=s.tile_size,
            tile_overlap=s.tile_overlap,
            device="cuda" if device == "cuda" else "cpu",
            half=s.device == "auto" and self.resources.cuda_available,
            enhance=self.enhance_params(),
        )

    def enhance_params(self) -> EnhanceParams:
        s = self.settings
        return EnhanceParams(
            sharpen=s.sharpen,
            denoise=s.denoise,
            deblur=s.deblur,
            jpeg_fix=s.jpeg_fix,
            texture_preserve=s.texture_preserve,
            edge_enhance=s.edge_enhance,
            anti_alias=s.anti_alias,
            halo_suppress=s.halo_suppress,
            banding_reduce=s.banding_reduce,
            chroma_denoise=s.chroma_denoise,
            skin_protect=s.skin_protect,
            output_sharpen=s.output_sharpen,
            color_restore=s.color_restore,
            dust_removal=s.dust_removal,
        )


def _icc_name(im) -> str:
    try:
        from PIL import ImageCms

        data = im.info.get("icc_profile")
        if not data:
            return "none"
        p = ImageCms.getOpenProfile(__import__("io").BytesIO(data))
        try:
            return ImageCms.getProfileDescription(p).strip()
        except Exception:
            return "embedded ICC profile"
    except Exception:
        return "none"
