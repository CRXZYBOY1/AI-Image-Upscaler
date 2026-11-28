"""Application settings: JSON persistence + defaults."""
from __future__ import annotations

import json
import logging
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path

from app.core.constants import APP_ID, DPI_CHOICES

log = logging.getLogger(__name__)


def _config_dir() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home())
    p = Path(base) / APP_ID
    p.mkdir(parents=True, exist_ok=True)
    return p


@dataclass
class Settings:
    # Language / theme
    language: str = "th"  # th | en
    theme: str = "halloween"  # halloween | dark
    simple_nav: bool = True  # sidebar shows only the daily-use pages
    font_scale: float = 1.0  # UI text size multiplier (1.0 / 1.15 / 1.3)
    render_scale: float = 1.0  # app-wide render resolution (1.0/1.1/1.25), applied on start

    # Compute
    device: str = "auto"  # auto | cuda | cpu
    gpu_device: int = 0
    tile_size: int = 512  # 0 = auto
    tile_overlap: int = 32
    batch_size: int = 1
    threads: int = 0  # 0 = auto

    # AI defaults
    default_model: str = "auto"
    default_mode: str = "balanced"
    ai_strength: float = 0.8
    ai_enabled: bool = True  # reference panel's "ใช้โมเดล AI" switch
    save_mode: bool = False  # cap 3x + tile 256
    tta: int = 0  # TTA ensemble: 0 | 2 | 4
    force_alpha: bool = False  # force RGBA output
    compare_after: bool = True  # auto split view when done
    noise_level: str = "light"  # none | light | medium | heavy | max
    face_protection: bool = False  # opt-in, off by default
    face_enhance_strength: float = 0.3
    text_protection: bool = True

    # Enhancement defaults (all off = identity)
    sharpen: float = 0.0
    denoise: float = 0.0
    deblur: float = 0.0
    jpeg_fix: float = 0.0
    texture_preserve: float = 0.5
    halo_suppress: float = 0.0
    banding_reduce: float = 0.0
    chroma_denoise: float = 0.0
    skin_protect: float = 0.5
    edge_enhance: float = 0.0
    anti_alias: float = 0.0
    output_sharpen: float = 0.0  # คมรอบสุดท้าย strength (radius follows print DPI)
    color_restore: float = 0.0  # ภาพเก่า: faded-colour recovery
    dust_removal: float = 0.0  # ภาพเก่า: dust/scratch removal

    # Print
    default_dpi: int = 300
    default_unit: str = "cm"
    aspect_lock: bool = True

    # Color
    default_rgb_profile: str = "sRGB IEC61966-2.1"
    default_cmyk_profile: str = ""
    rendering_intent: str = "perceptual"
    black_point_compensation: bool = True

    # Export
    default_output_folder: str = ""
    last_export_dir: str = ""  # folder of the last save the user picked
    default_export_format: str = "png"
    default_export_color: str = "RGB"
    tiff_compression: str = "lzw"  # lzw | zip | none
    tiff_bits: int = 8  # 8 | 16
    pdf_bleed_mm: float = 3.0
    pdf_crop_marks: bool = True

    # Temp
    temp_folder: str = ""

    # Window geometry (per machine — customers run 720p laptops to 4K monitors)
    win_w: int = 0  # last normal (non-maximized) size; 0 = never saved
    win_h: int = 0
    win_maximized: bool = False

    # Update
    auto_update_check: bool = True  # kept for compat; startup check is forced
    update_manifest_url: str = ""  # overrides constants.UPDATE_MANIFEST_URL when set
    auto_save_result: bool = True  # write the upscaled result to the output folder
    open_folder_after_save: bool = True  # pop Explorer on the saved file
    recent_files: list = field(default_factory=list)  # most-recent-first, capped at 10

    def save(self) -> Path:
        path = _config_dir() / "settings.json"
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(asdict(self), indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(path)
        return path

    @classmethod
    def load(cls) -> "Settings":
        path = _config_dir() / "settings.json"
        if not path.exists():
            return cls()
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            known = {f for f in cls().__dataclass_fields__}
            return cls(**{k: v for k, v in data.items() if k in known})
        except Exception as e:  # corrupt config -> defaults, never crash
            log.warning("settings load failed (%s), using defaults", e)
            return cls()

    def output_dir(self) -> Path:
        if self.default_output_folder:
            p = Path(self.default_output_folder)
        else:
            p = _config_dir() / "output"
        p.mkdir(parents=True, exist_ok=True)
        return p

    def export_start_dir(self) -> Path:
        """Folder the save dialog opens in: the folder the user last saved
        into, falling back to the configured output folder. A remembered
        folder that vanished (deleted, USB drive unplugged) falls back too —
        the dialog never opens on a dead path."""
        if self.last_export_dir:
            p = Path(self.last_export_dir)
            if p.is_dir():
                return p
        return self.output_dir()

    def remember_export_dir(self, path: str | Path) -> None:
        """Persist the folder of the file the user just chose to save."""
        p = Path(path)
        folder = p if p.is_dir() else p.parent
        self.last_export_dir = str(folder)

    def temp_dir(self) -> Path:
        if self.temp_folder:
            p = Path(self.temp_folder)
        else:
            p = _config_dir() / "temp"
        p.mkdir(parents=True, exist_ok=True)
        return p

    def model_dir(self) -> Path:
        local = Path(__file__).resolve().parents[2] / "assets" / "models"
        p = local if local.exists() else _config_dir() / "models"
        p.mkdir(parents=True, exist_ok=True)
        return p

    def icc_dir(self) -> Path:
        local = Path(__file__).resolve().parents[2] / "assets" / "icc"
        p = local if local.exists() else _config_dir() / "icc"
        p.mkdir(parents=True, exist_ok=True)
        return p

    def user_icc_dir(self) -> Path:
        """Where imported ICC profiles go. Lives in APPDATA, so app updates
        can never overwrite a profile the shop added."""
        p = _config_dir() / "icc"
        p.mkdir(parents=True, exist_ok=True)
        return p

    def icc_dirs(self) -> list[Path]:
        """Folder scan order for ICC profiles: imported profiles first (they
        win name clashes), then profiles bundled with the app."""
        dirs: list[Path] = []
        for d in (self.user_icc_dir(), self.icc_dir()):
            if d not in dirs:
                dirs.append(d)
        return dirs


# DPI choices re-exported for UI
DPI_CHOICES = DPI_CHOICES
