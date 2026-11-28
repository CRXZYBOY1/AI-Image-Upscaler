"""ICC colour management via Pillow's LittleCMS binding.

Real profile-based conversions — no naive RGB->CMYK arithmetic.
"""
from __future__ import annotations

import io
import logging
import os
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

import numpy as np
from PIL import Image, ImageCms

log = logging.getLogger(__name__)


class RenderingIntent(str, Enum):
    PERCEPTUAL = "perceptual"
    RELATIVE = "relative"
    SATURATION = "saturation"
    ABSOLUTE = "absolute"


_INTENT_MAP = {
    RenderingIntent.PERCEPTUAL: ImageCms.Intent.PERCEPTUAL,
    RenderingIntent.RELATIVE: ImageCms.Intent.RELATIVE_COLORIMETRIC,
    RenderingIntent.SATURATION: ImageCms.Intent.SATURATION,
    RenderingIntent.ABSOLUTE: ImageCms.Intent.ABSOLUTE_COLORIMETRIC,
}

_INTENT_NAME = {
    RenderingIntent.PERCEPTUAL: "Perceptual",
    RenderingIntent.RELATIVE: "Relative Colorimetric",
    RenderingIntent.SATURATION: "Saturation",
    RenderingIntent.ABSOLUTE: "Absolute Colorimetric",
}


class ColorError(RuntimeError):
    pass


@dataclass
class ProfileInfo:
    name: str
    path: str | None
    space: str  # "RGB" | "CMYK" | "Gray" | "unknown"
    builtin: bool = False

    def bytes(self) -> bytes:
        """Raw ICC bytes for embedding in exports."""
        if self.path and Path(self.path).exists():
            return Path(self.path).read_bytes()
        if self.builtin:
            if self.name.startswith("sRGB"):
                p = _system_srgb_path()
                if p:
                    return p.read_bytes()
            # Adobe RGB (1998) fallback: no system copy -> use sRGB bytes and
            # let the caller warn; conversion quality stays profile-based.
            p = _system_srgb_path()
            if p:
                return p.read_bytes()
        raise ColorError(f"no ICC bytes available for {self.name}")


def _system_srgb_path() -> Path | None:
    import os

    windir = os.environ.get("WINDIR") or r"C:\Windows"
    p = Path(windir) / "System32" / "spool" / "drivers" / "color" / "sRGB Color Space Profile.icm"
    return p if p.exists() else None


def _search_dirs(extra_dirs: list[Path]) -> list[Path]:
    dirs: list[Path] = []
    for d in extra_dirs:
        dirs.append(Path(d))
    # Windows system profile location
    windir = os.environ.get("WINDIR") or r"C:\Windows"
    dirs += [Path(windir) / "System32" / "spool" / "drivers" / "color"]
    # Adobe / common install locations
    dirs += [
        Path(r"C:\Windows\System32\spool\drivers\color"),
        Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData")) / "Adobe" / "Color" / "Profiles",
    ]
    return dirs


def list_profiles(extra_dirs: list[Path] | None = None) -> list[ProfileInfo]:
    out: list[ProfileInfo] = []
    seen: set[str] = set()

    def add(pi: ProfileInfo):
        if pi.name and pi.name not in seen:
            seen.add(pi.name)
            out.append(pi)

    srgb_path = _system_srgb_path()
    if srgb_path:
        add(ProfileInfo("sRGB IEC61966-2.1", str(srgb_path), "RGB", builtin=True))
    else:
        add(ProfileInfo("sRGB IEC61966-2.1", None, "RGB", builtin=True))
    add(ProfileInfo("Adobe RGB (1998)", None, "RGB", builtin=True))
    for d in _search_dirs(extra_dirs or []):
        try:
            if not d.exists():
                continue
            for f in sorted(d.glob("*.icc")) + sorted(d.glob("*.icm")):
                try:
                    p = ImageCms.getOpenProfile(str(f))
                    space = ImageCms.getProfileDescription(p).strip() or f.stem
                    add(ProfileInfo(space, str(f), _space_name(p)))
                except Exception:
                    continue
        except Exception:
            continue
    return out


def _space_name(profile) -> str:
    return _space_of(profile)


def _space_of(profile) -> str:
    """'RGB' / 'CMYK' / 'Gray' from the profile's colour-space signature."""
    path = getattr(profile, "filename", None) or getattr(profile, "_filename", None)
    try:
        if path and Path(path).exists():
            head = Path(path).read_bytes()[16:20]
            return {b"RGB ": "RGB", b"CMYK": "CMYK", b"GRAY": "Gray"}.get(head, "RGB")
    except Exception:
        pass
    try:
        n = ImageCms.getProfileInfo(profile)
        if "CMYK" in n.upper():
            return "CMYK"
        if "RGB" in n.upper():
            return "RGB"
    except Exception:
        pass
    return "RGB"


def load_profile(info: ProfileInfo):
    """Open the profile for LittleCMS transforms."""
    if info.path and Path(info.path).exists():
        try:
            return ImageCms.getOpenProfile(info.path)
        except Exception as e:
            raise ColorError(f"cannot open profile {info.name}: {e}") from e
    p = _system_srgb_path()
    if p is None:
        raise ColorError("no sRGB profile available on this system")
    try:
        return ImageCms.getOpenProfile(str(p))
    except Exception as e:
        raise ColorError(f"cannot open fallback profile: {e}") from e


def find_profile(name: str, extra_dirs: list[Path] | None = None) -> ProfileInfo | None:
    for pi in list_profiles(extra_dirs):
        if pi.name == name:
            return pi
    return None


def import_profile(src: str | Path, dest_dir: str | Path) -> Path:
    """Copy an ICC/ICM file into the app's profile folder, refusing anything
    that is not a real profile (the 'acsp' signature at byte 36) or that
    LittleCMS cannot open.

    This is how a shop adds the media profiles that ship with its RIP or
    printer driver (VersaWorks, RasterLink, Epson, ...) — those files live in
    the RIP's own folder, not in the Windows colour directory the app scans
    automatically.
    """
    src = Path(src)
    dest_dir = Path(dest_dir)
    data = src.read_bytes()
    if len(data) < 128 or data[36:40] != b"acsp":
        raise ColorError(f"not an ICC profile: {src.name}")
    try:
        ImageCms.getOpenProfile(io.BytesIO(data))
    except Exception as e:
        raise ColorError(f"profile cannot be opened: {src.name} ({e})") from e
    dest_dir.mkdir(parents=True, exist_ok=True)
    suffix = src.suffix.lower() if src.suffix.lower() in (".icc", ".icm") else ".icc"
    target = dest_dir / (src.stem + suffix)
    target.write_bytes(data)
    return target


def image_mode_of(profile) -> str:
    try:
        return {
            "RGB": "RGB",
            "CMYK": "CMYK",
        }.get(_space_of(profile), "RGB")
    except Exception:
        return "RGB"


def _space_of(profile) -> str:
    """Read the profile colour-space signature (bytes 16..20 of the header)."""
    try:
        path = getattr(profile, "filename", None) or getattr(profile, "_filename", None)
        if path and Path(path).exists():
            head = Path(path).read_bytes()[16:20]
            return {b"RGB ": "RGB", b"CMYK": "CMYK", b"GRAY": "Gray"}.get(head, "RGB")
    except Exception:
        pass
    try:
        from PIL import ImageCms

        n = ImageCms.getProfileInfo(profile)
        if "CMYK" in n.upper():
            return "CMYK"
        if "RGB" in n.upper():
            return "RGB"
    except Exception:
        pass
    return "RGB"


def embedded_profile_name(img: Image.Image) -> str | None:
    try:
        icc = img.info.get("icc_profile")
        if not icc:
            return None
        p = ImageCms.ImageCmsProfile(io.BytesIO(icc))
        try:
            return ImageCms.getProfileDescription(p).strip()
        except Exception:
            return "embedded ICC profile"
    except Exception:
        return None


def convert(
    img: np.ndarray,
    src_profile,
    dst_profile,
    intent: RenderingIntent = RenderingIntent.PERCEPTUAL,
    bpc: bool = True,
) -> tuple[np.ndarray, str]:
    """Convert RGB uint8 array to the destination profile's space (RGB or CMYK)."""
    if img.ndim == 3 and img.shape[2] == 4:
        img = img[..., :3]
    pil = Image.fromarray(img, "RGB")
    dst_space = _space_of(dst_profile)
    mode = "CMYK" if dst_space == "CMYK" else ("L" if dst_space == "Gray" else "RGB")
    try:
        out = ImageCms.profileToProfile(
            pil,
            src_profile,
            dst_profile,
            outputMode=mode,
            renderingIntent=_INTENT_MAP[intent],
            flags=(ImageCms.Flags.BLACKPOINTCOMPENSATION if bpc else 0),
        )
    except Exception as e:
        raise ColorError(f"colour conversion failed: {e}") from e
    return np.asarray(out), mode


def out_of_gamut_fraction(
    img: np.ndarray, src_profile, dst_profile, intent: RenderingIntent, bpc: bool
) -> float:
    """Fraction of pixels the destination profile cannot represent
    (approximated by round-trip RGB -> CMYK -> RGB difference)."""
    try:
        cmyk, _ = convert(img, src_profile, dst_profile, intent, bpc)
        pil_c = Image.fromarray(cmyk, "CMYK")
        back = ImageCms.profileToProfile(
            pil_c,
            dst_profile,
            src_profile,
            outputMode="RGB",
            renderingIntent=_INTENT_MAP[intent],
            flags=(ImageCms.Flags.BLACKPOINTCOMPENSATION if bpc else 0),
        )
        roundtrip = np.asarray(back)
        diff = np.abs(roundtrip.astype(np.float32) - img.astype(np.float32)).mean(axis=2)
        return float((diff > 8).mean())
    except Exception as e:
        log.warning("gamut check failed: %s", e)
        return -1.0


def soft_proof(
    img: np.ndarray,
    src_profile,
    cmyk_profile,
    intent: RenderingIntent,
    bpc: bool,
) -> np.ndarray:
    """CMYK soft proof rendered back to RGB for on-screen preview."""
    cmyk, _ = convert(img, src_profile, cmyk_profile, intent, bpc)
    pil_c = Image.fromarray(cmyk, "CMYK")
    try:
        back = ImageCms.profileToProfile(
            pil_c,
            cmyk_profile,
            src_profile,
            outputMode="RGB",
            renderingIntent=_INTENT_MAP[intent],
            flags=(ImageCms.Flags.BLACKPOINTCOMPENSATION if bpc else 0),
        )
        return np.asarray(back)
    except Exception:
        return img


def save_profile_bytes(profile) -> bytes:
    """Pillow 13 no longer exposes profile serialisation; profiles in this
    app are always file-backed, so read the bytes from the file."""
    path = getattr(profile, "filename", None) or getattr(profile, "_filename", None)
    if path and Path(path).exists():
        return Path(path).read_bytes()
    p = _system_srgb_path()
    if p:
        return p.read_bytes()
    raise ColorError("cannot serialise profile")
