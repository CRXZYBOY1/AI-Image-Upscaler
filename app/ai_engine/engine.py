"""AI upscaling engine: model selection, tiled inference, mode pipelines.

All processing happens on numpy uint8 arrays (H, W, 3) or (H, W, 4).
Tensors are created per tile and released; never one giant tensor on GPU.
"""
from __future__ import annotations

import logging
import math
import time
from dataclasses import dataclass, field
from enum import Enum

import numpy as np

log = logging.getLogger(__name__)

# GAN nets re-create the source's aliased diagonals as crisp stair steps
# (ขอบแตก) — the anti-alias pass exists for them, and text protection must
# keep guarding their letterforms. No-GAN nets (realesrnet / SPAN / NAFNet /
# animevideov3) already have clean, faithful edges.
_GAN_STAIR_MODELS = {
    "nomos8k-dat-x4",
    "swinir-realsr-x4",
    "esrgan-srx4-df2k",
    "realesr-general-x4v3",
}


class Mode(str, Enum):
    MAX_QUALITY = "max_quality"
    BALANCED = "balanced"
    FIDELITY = "fidelity"
    PRINT = "print"
    TEXT_LOGO = "text_logo"
    PORTRAIT = "portrait"


@dataclass
class UpscaleRequest:
    factor: float = 2.0  # 1x..8x
    target_width: int = 0  # if >0 with target_height, overrides factor
    target_height: int = 0
    mode: Mode = Mode.BALANCED
    model_key: str = "auto"  # auto -> content-based selection; "none" -> no AI
    ai_strength: float = 0.6
    tta: int = 0  # TTA ensemble: 0 | 2 | 4
    face_protection: bool = False
    face_enhance: float = 0.0
    identity_protection: float = 0.5
    text_protection: bool = False
    tile_size: int = 512
    tile_overlap: int = 32
    device: str = "auto"
    half: bool = True
    enhance: object = None  # EnhanceParams from the work-mode preset, applied post-upscale


@dataclass
class UpscaleStats:
    model_used: str = ""
    device_used: str = ""
    tiles: int = 0
    fallback_tiles: int = 0
    seconds: float = 0.0
    content: dict = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    qc_flag: str = ""  # 'stair' = the model added grid-step artifacts (see _qc_check)


class CancelToken:
    def __init__(self):
        import threading

        self._ev = threading.Event()

    def cancel(self):
        self._ev.set()

    @property
    def cancelled(self) -> bool:
        return self._ev.is_set()

    def check(self):
        if self._ev.is_set():
            raise CancelledError("processing cancelled by user")


class CancelledError(RuntimeError):
    pass


class EngineError(RuntimeError):
    pass


class _NanOutput(RuntimeError):
    """Model emitted NaN — fp16 overflow on some GPUs (DAT-era attention)."""


class _HalfUnsupported(RuntimeError):
    """Model hit a float32-only op while running in half precision."""


def _looks_like_half_error(e: Exception) -> bool:
    m = str(e).lower()
    return "half" in m and "float" in m


# Architectures whose forward pass mixes in float32 constants. Converting them
# to half makes every tile raise "expected scalar type Float but found Half",
# and run_tiled() would then quietly substitute a Lanczos resize — the customer
# sees "ขยายแล้วแต่ไม่คม" with no error. Load these as fp32 from the start.
_FP32_ONLY = ("swinir",)


def _arch_is_fp32_only(desc, key: str) -> bool:
    arch = ""
    try:
        arch = str(getattr(getattr(desc, "architecture", None), "id", "") or "")
    except Exception:
        arch = ""
    if not arch:
        try:  # fall back to the catalog's own arch label
            from app.model_manager.manager import BY_KEY

            spec = BY_KEY.get(key)
            arch = getattr(spec, "arch", "") if spec else ""
        except Exception:
            arch = ""
    arch = arch.lower()
    return any(marker in arch for marker in _FP32_ONLY)


# ---------------------------------------------------------------- analysis


def content_profile(img: np.ndarray) -> dict:
    """Cheap analysis that drives auto model selection and warnings."""
    import cv2

    h, w = img.shape[:2]
    scale = min(1.0, 512 / max(h, w))
    small = cv2.resize(img, (max(1, int(w * scale)), max(1, int(h * scale))), interpolation=cv2.INTER_AREA)
    gray = cv2.cvtColor(small, cv2.COLOR_RGB2GRAY) if small.ndim == 3 else small
    hsv = cv2.cvtColor(small, cv2.COLOR_RGB2HSV) if small.ndim == 3 else None
    sat_mean = float(hsv[..., 1].mean()) if hsv is not None else 0.0
    sat_std = float(hsv[..., 1].std()) if hsv is not None else 0.0
    edges = cv2.Canny(gray, 60, 160)
    edge_density = float((edges > 0).mean())
    lines = cv2.HoughLinesP(edges, 1, np.pi / 180, threshold=40, minLineLength=25, maxLineGap=3)
    line_count = 0 if lines is None else len(lines)
    flat = small.reshape(-1, small.shape[2]) if small.ndim == 3 else small.reshape(-1, 1)
    uniq = len(np.unique(flat, axis=0)) if flat.shape[0] < 300000 else 0
    blur = cv2.GaussianBlur(gray, (3, 3), 0)
    noise = float(np.abs(gray.astype(np.float32) - blur.astype(np.float32)).mean())
    # JPEG blocking: 8x8 grid discontinuity. The absolute number depends on how
    # busy the picture is, so the *ratio* against the average neighbour
    # difference is what flags a re-compressed file. Measured on a
    # NATIVE-resolution centre window: downscaling blurs the 8-px blocks away
    # (a q30 2000px file reads 1.06 after downscale but 3.23 at 1:1), which
    # would hide exactly the files we care about. Native 1:1 readings:
    # clean render 0.94, jpeg q85 1.25, q60 1.72, q30 3.23 -> threshold 1.25.
    def _grid_ratio(g: np.ndarray) -> float:
        if g.shape[0] < 16 or g.shape[1] < 16:
            return 1.0
        d_v = np.abs(np.diff(g.astype(np.float32), axis=0))
        d_h = np.abs(np.diff(g.astype(np.float32), axis=1))
        return float(
            max(
                d_v[7::8].mean() / max(1e-6, d_v.mean()),
                d_h[:, 7::8].mean() / max(1e-6, d_h.mean()),
            )
        )

    if gray.shape[0] >= 16 and gray.shape[1] >= 16:
        d_v = np.abs(np.diff(gray.astype(np.float32), axis=0))
        d_h = np.abs(np.diff(gray.astype(np.float32), axis=1))
        blocking = float(max(d_v[7::8].mean(), d_h[:, 7::8].mean()))
    else:
        blocking = 0.0
    full_gray = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY) if img.ndim == 3 else img
    wy, wx = max(0, (h - 512) // 2), max(0, (w - 512) // 2)
    blocking_ratio = _grid_ratio(full_gray[wy:wy + 512, wx:wx + 512])
    # blur meter: variance of the Laplacian on the 512 analysis window. Flat
    # art also reads low here, so the deblur rule additionally requires a
    # photo-like colour count.
    sharpness = float(cv2.Laplacian(gray, cv2.CV_32F).var())
    return {
        "saturation": sat_mean,
        "sat_spread": sat_std,
        "edge_density": edge_density,
        "line_count": line_count,
        "unique_colors": uniq,
        "noise": noise,
        "blocking": blocking,
        "blocking_ratio": blocking_ratio,
        "sharpness": sharpness,
        "width": w,
        "height": h,
    }


def has_text_or_logo(profile: dict) -> bool:
    return profile["line_count"] > 12 or profile["edge_density"] > 0.08


def auto_model_key(
    profile: dict, mode: Mode, is_installed=None, device: str = "", factor: float = 0.0
) -> str:
    """Pick the sharpest model that fits the job AND is on disk.

    Shop rule (v1.0.2): photos get the sharpest transformer the customer has
    downloaded; anything with letterforms stays on the no-GAN net, whose edges
    never hallucinate — for print that outranks raw sharpness (งานไม่แตก).

    Light tier (SPAN, 4 MB): the sharp tier is a 136-309 MB download, and on a
    CPU-only machine those take minutes. SPAN measured sharper AND twice as fast
    as the all-rounder on CPU (10.9x vs 5.9x edge energy) and it is trained on
    jpg q40 sources, where it beat even the 295 MB DAT (17.7x vs 12.4x). It is
    never used for letterforms: on flat-colour artwork it magnifies JPEG blocks,
    which is a print defect (realesrnet stays 51x there vs SPAN's 41x).

    Deblur tier (NAFNet, 1x): a badly blurred photo (motion / out-of-focus)
    gains more from a restore pass than from any SR net — but only at small
    factors, and only on photo-like content (flat art also reads "blurry").
    """
    sharp_photo = ("nomos8k-dat-x4", "swinir-realsr-x4")
    light_photo = "4xnomosuni-span"
    deblur = "nafnet-deblur"

    def _installed(k: str) -> bool:
        return is_installed is None or is_installed(k)

    def _sharpest_installed(chain):
        if is_installed is None:
            return chain[0]
        for k in chain:
            if is_installed(k):
                return k
        return None

    if mode is Mode.MAX_QUALITY:
        for k in sharp_photo:
            if is_installed is None or is_installed(k):
                return k
    # Flat graphic art = a limited palette on smooth fills. Saturation alone
    # catches any colourful photo (a q60 phone photo reads saturation 140), so
    # the unique-colour count is the real signal: cel art measures 0.5-7k
    # colours, photos 15k+.
    flat_graphic = (
        bool(profile["unique_colors"])
        and profile["unique_colors"] < 4096
        and profile["edge_density"] > 0.03
    )
    text_or_logo = has_text_or_logo(profile)
    # Anime/2D art is a limited palette on flat fills: even after JPEG the
    # 512-downscale keeps the unique-colour count low. The old threshold
    # (20000) swallowed re-compressed *photos* — a q60 phone photo measured
    # 14.9k unique colours and got the anime model. Art measures 0.5-7.1k.
    anime_like = (
        profile.get("width", 0) >= 480
        and profile.get("height", 0) >= 320
        and profile["saturation"] > 70
        and profile["sat_spread"] < 60
        and bool(profile["unique_colors"])
        and profile["unique_colors"] < 8000
    )
    if mode is Mode.TEXT_LOGO or (mode is Mode.PRINT and text_or_logo):
        return "realesrnet-x4plus"  # no-GAN: safest letterforms
    if mode in (Mode.FIDELITY,):
        return "realesrnet-x4plus"
    # severely blurred photo at a small factor: the restore net beats every
    # SR model here (it removes the blur instead of magnifying it)
    blurred_photo = (
        bool(profile["unique_colors"])
        and profile["unique_colors"] >= 8000
        and profile.get("sharpness", 999.0) < 60.0
        and not text_or_logo
        and not flat_graphic
        and not anime_like
        and 0.0 < factor <= 2.05
    )
    if blurred_photo and _installed(deblur):
        return deblur
    if mode is Mode.PORTRAIT:
        return "realesr-general-x4v3"
    if flat_graphic and not text_or_logo:
        return "esrgan-srx4-df2k"
    if anime_like:
        return "realesr-animevideov3"
    # photos
    jpeg_hurt = (
        profile.get("blocking_ratio", 1.0) >= 1.25 and profile.get("unique_colors", 0) >= 8000
    )  # flat vector art also shows a high grid ratio but only a handful of colours
    if (device.startswith("cpu") or jpeg_hurt) and _installed(light_photo):
        return light_photo
    picked = _sharpest_installed(sharp_photo)
    if picked:
        return picked
    if _installed(light_photo):
        return light_photo  # sharper than the all-rounder on clean and jpeg sources
    return "realesr-general-x4v3"


# ---------------------------------------------------------------- tiling


def _feather_mask(th: int, tw: int, overlap: int) -> np.ndarray:
    m = np.ones((th, tw), np.float32)
    r = overlap // 2
    if r > 0 and th > 2 * r and tw > 2 * r:
        ramp_x = np.linspace(0.0, 1.0, r, dtype=np.float32)
        ramp_y = np.linspace(0.0, 1.0, r, dtype=np.float32)
        m[:r, :] *= ramp_y[:, None]
        m[-r:, :] *= ramp_y[::-1][:, None]
        m[:, :r] *= ramp_x[None, :]
        m[:, -r:] *= ramp_x[::-1][None]
    return m


def _tile_starts(size: int, tile: int, overlap: int):
    """Yield (start, end) covering [0, size) with overlap, no gap."""
    step = max(1, tile - overlap)
    starts = list(range(0, max(1, size - overlap), step))
    starts.append(max(0, size - tile))
    seen, out = set(), []
    for s in starts:
        s = min(max(0, s), max(0, size - tile)) if size > tile else 0
        if s in seen:
            continue
        seen.add(s)
        out.append((s, min(s + tile, size)))
    if not out:
        out = [(0, size)]
    return out


def run_tiled(
    fn,
    img: np.ndarray,
    tile: int,
    overlap: int,
    out_scale: float,
    channels: int,
    progress_cb=None,
    cancel: CancelToken | None = None,
):
    """Apply fn(tile_uint8) -> upscaled uint8 tile over img, feather-blend overlaps.

    Returns (result, n_tiles, n_fallback).
    """
    h, w = img.shape[:2]
    th_tiles = _tile_starts(h, tile, overlap)
    tw_tiles = _tile_starts(w, tile, overlap)
    n_tiles = len(th_tiles) * len(tw_tiles)
    out_h = max(1, int(round(h * out_scale)))
    out_w = max(1, int(round(w * out_scale)))
    canvas = np.zeros((out_h, out_w, channels), np.float64)
    weight = np.zeros((out_h, out_w), np.float64)
    done = 0
    fallback = 0
    for (y0, y1) in th_tiles:
        for (x0, x1) in tw_tiles:
            if cancel is not None:
                cancel.check()
            src = img[y0:y1, x0:x1]
            try:
                res = fn(src)
            except Exception as e:  # OOM or model failure on this tile
                log.warning("tile (%d,%d) failed: %s — falling back", x0, y0, e)
                res = cv2_resize(src, out_scale)
                fallback += 1
            if res is None:
                res = cv2_resize(src, out_scale)
                fallback += 1
            oy0, oy1 = int(round(y0 * out_scale)), int(round(y1 * out_scale))
            ox0, ox1 = int(round(x0 * out_scale)), int(round(x1 * out_scale))
            oy1, ox1 = min(oy1, out_h), min(ox1, out_w)
            if res.shape[0] != oy1 - oy0 or res.shape[1] != ox1 - ox0:
                res = cv2_resize_to(res, ox1 - ox0, oy1 - oy0)
            m = _feather_mask(oy1 - oy0, ox1 - ox0, int(round(overlap * out_scale)))
            canvas[oy0:oy1, ox0:ox1] += res.astype(np.float64) * m[..., None]
            weight[oy0:oy1, ox0:ox1] += m
            done += 1
            if progress_cb:
                progress_cb(done, n_tiles)
    weight[weight == 0] = 1.0
    out = canvas / weight[..., None]
    return np.clip(out, 0, 255).astype(np.uint8), n_tiles, fallback


def cv2_resize(img: np.ndarray, scale: float) -> np.ndarray:
    import cv2

    h, w = img.shape[:2]
    return cv2_resize_to(img, max(1, int(round(w * scale))), max(1, int(round(h * scale))))


def cv2_resize_to(img: np.ndarray, w: int, h: int) -> np.ndarray:
    import cv2

    interp = cv2.INTER_LANCZOS4 if (w * h) > (img.shape[1] * img.shape[0]) else cv2.INTER_AREA
    return cv2.resize(img, (w, h), interpolation=interp)


# ---------------------------------------------------------------- model runner


class ModelRunner:
    """Loads a model once and runs tiles through it on the chosen device.

    tta: test-time augmentation ensemble size (0, 2 or 4).
      2 = average with the horizontally flipped pass,
      4 = additionally the vertical and both-flipped passes.
      Each extra pass costs one extra inference per tile.
    """

    def __init__(self, manager, model_key: str, device: str, half: bool = True, tta: int = 0):
        self._manager = manager
        self.desc, self.model = manager.load(model_key, device, half=half)
        self.device = device
        self.key = model_key
        self.scale = float(getattr(self.desc, "scale", 4) or 4)
        if half and device.startswith("cuda") and _arch_is_fp32_only(self.desc, model_key):
            half = False
            self.desc, self.model = manager.load(model_key, device, half=False)
        self.fp16 = half and device.startswith("cuda")
        self.fp16_degraded = False  # set when fp16 had to be abandoned mid-run
        self.tta = max(0, min(4, int(tta)))

    def _to_tensor(self, tile: np.ndarray, half: bool | None = None):
        import torch

        a = np.ascontiguousarray(tile.astype(np.float32) / 255.0)
        t = torch.from_numpy(a).permute(2, 0, 1).unsqueeze(0)
        t = t.to(self.device, non_blocking=True)
        if self.fp16 if half is None else half:
            t = t.half()
        return t

    def _run_once(self, tile: np.ndarray, half: bool | None = None) -> np.ndarray:
        import torch

        try:
            with torch.no_grad():
                out = self.model(self._to_tensor(tile, half=half))
        except RuntimeError as e:
            if self.fp16 and _looks_like_half_error(e):
                raise _HalfUnsupported(str(e)) from e
            raise
        if isinstance(out, (tuple, list)):
            out = out[0]
        if bool(torch.isnan(out).any()):
            raise _NanOutput("model produced NaN (fp16 overflow?)")
        out = out.float().clamp(0, 1).squeeze(0).permute(1, 2, 0).cpu().numpy()
        return (out * 255.0 + 0.5).astype(np.uint8)

    def _run_tile(self, tile: np.ndarray) -> np.ndarray:
        """One inference with a numeric guard.

        Two ways fp16 goes wrong on real GPUs, both of which used to produce a
        silently wrong picture instead of an error:
          - attention-heavy models (DAT) overflow to NaN — that used to ship a
            black result;
          - float32-only ops (SwinIR) raise on the first tile — run_tiled()
            then fell back to Lanczos, i.e. no AI at all.
        Either way the weights re-load in fp32 (cached by the manager) and
        every later tile stays fp32."""
        if self.fp16_degraded:
            return self._run_once(tile, half=False)
        try:
            return self._run_once(tile)
        except (_NanOutput, _HalfUnsupported):
            return self._degrade(tile)

    def _degrade(self, tile: np.ndarray) -> np.ndarray:
        self.fp16_degraded = True
        self.fp16 = False
        self.desc, self.model = self._manager.load(self.key, self.device, half=False)
        try:
            self.model = self.model.float()  # belt & suspenders vs Half weights
        except Exception:
            pass
        return self._run_once(tile, half=False)

    def __call__(self, tile: np.ndarray) -> np.ndarray:
        import cv2
        import torch

        if tile.ndim == 2:
            tile = np.stack([tile] * 3, axis=-1)
        if tile.shape[2] == 4:  # alpha handled by caller
            tile = tile[..., :3]
        if tile.shape[2] == 1:
            tile = np.repeat(tile, 3, axis=2)
        try:
            out = self._run_tile(tile)
            if self.tta >= 2:
                acc = out.astype(np.float32) + cv2.flip(self._run_tile(cv2.flip(tile, 1)), 1).astype(np.float32)
                out = (acc / 2.0).astype(np.uint8)
            if self.tta >= 4:
                acc = out.astype(np.float32)
                acc += cv2.flip(self._run_tile(cv2.flip(tile, 0)), 0).astype(np.float32)
                acc += cv2.flip(self._run_tile(cv2.flip(tile, -1)), -1).astype(np.float32)
                out = (acc / 3.0).astype(np.uint8)
            return out
        except torch.cuda.OutOfMemoryError:
            try:
                torch.cuda.empty_cache()
            except Exception:
                pass
            raise
        except Exception:
            raise
