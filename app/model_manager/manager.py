"""AI model catalog, download, verification, loading.

Uses spandrel for architecture inference: it loads Real-ESRGAN / SwinIR /
ESRGAN .pth and .safetensors checkpoints without vendoring their code.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
import threading
import urllib.request
from dataclasses import dataclass
from pathlib import Path

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class ModelSpec:
    key: str
    name: str
    url: str
    size_mb: int
    scale: int  # native output scale of the network
    vram_mb: int  # rough requirement at 512 tile
    arch: str
    license_note: str
    tags: tuple[str, ...] = ()
    sha256: str | None = None  # pinned when published upstream


# Only models with permissive licenses (BSD/Apache-2.0/MIT/CC-BY).
# Verified URLs from the xinntao/Real-ESRGAN GitHub releases API.
CATALOG: tuple[ModelSpec, ...] = (
    ModelSpec(
        key="realesr-general-x4v3",
        name="Real-ESRGAN General x4v3",
        url="https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.5.0/realesr-general-x4v3.pth",
        size_mb=5,
        scale=4,
        vram_mb=1200,
        arch="RRDBNet",
        license_note="BSD-3-Clause (Real-ESRGAN)",
        sha256="8dc7edb9ac80ccdc30c3a5dca6616509367f05fbc184ad95b731f05bece96292",
        tags=("photo", "general", "default"),
    ),
    ModelSpec(
        key="realesrnet-x4plus",
        name="Real-ESRNet x4plus (no GAN)",
        url="https://github.com/xinntao/Real-ESRGAN/releases/download/v0.1.1/RealESRNet_x4plus.pth",
        size_mb=64,
        scale=4,
        vram_mb=1200,
        arch="RRDBNet",
        license_note="BSD-3-Clause (Real-ESRGAN)",
        sha256="a820b9bde89a874d7599d545567308ce6c128fc8754a53208eda016d40aa81df",
        tags=("fidelity", "print", "text", "logo", "no-gan"),
    ),
    ModelSpec(
        key="esrgan-srx4-df2k",
        name="ESRGAN SRx4 DF2KOST",
        url="https://github.com/xinntao/Real-ESRGAN/releases/download/v0.1.1/ESRGAN_SRx4_DF2KOST_official-ff704c30.pth",
        size_mb=63,
        scale=4,
        vram_mb=1100,
        arch="RRDBNet",
        license_note="Apache-2.0 (ESRGAN)",
        sha256="ff704c30ff560305e48ed1f4db895e525ab6bc81a46fafe80c0094a271c806d9",
        tags=("artwork", "illustration"),
    ),
    ModelSpec(
        key="realesr-animevideov3",
        name="Real-ESRGAN AnimeVideo v3 (XS)",
        url="https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.5.0/realesr-animevideov3.pth",
        size_mb=2,
        scale=4,
        vram_mb=400,
        arch="RRDBNet",
        license_note="BSD-3-Clause (Real-ESRGAN)",
        sha256="b8a8376811077954d82ca3fcf476f1ac3da3e8a68a4f4d71363008000a18b75d",
        tags=("anime", "cartoon", "fast"),
    ),
    # --- maximum-sharpness tier (transformer arches, slower + heavier) ---
    ModelSpec(
        key="swinir-realsr-x4",
        name="SwinIR Real-SR x4 (Sharp)",
        url="https://github.com/JingyunLiang/SwinIR/releases/download/v0.0/003_realSR_BSRGAN_DFOWMFC_s64w8_SwinIR-L_x4_GAN.pth",
        size_mb=136,
        scale=4,
        vram_mb=3000,
        arch="SwinIR",
        license_note="Apache-2.0 (SwinIR)",
        sha256="99adfa91350a84c99e946c1eb3d8fce34bc28f57d807b09dc8fe40a316328c0a",
        tags=("photo", "sharp", "heavy"),
    ),
    ModelSpec(
        key="nomos8k-dat-x4",
        name="Nomos8k DAT x4 (Ultra Sharp)",
        url="https://huggingface.co/tobstudios/4xNomos8kDAT/resolve/main/4xNomos8kDAT.pth",
        size_mb=309,
        scale=4,
        vram_mb=3000,
        arch="DAT",
        license_note="CC-BY-4.0 (Helaman)",
        sha256="c1c87b04c261251264cd83e2bc90f49c9d5280bf18309e7b9919f1a8b27f53c6",
        tags=("photo", "sharp", "heavy", "detail"),
    ),
    # --- light tier: for machines with no usable GPU (or a big batch of files)
    ModelSpec(
        key="4xnomosuni-span",
        name="NomosUni SPAN x4 (Fast)",
        url="https://huggingface.co/Phips/4xNomosUni_span_multijpg/resolve/main/4xNomosUni_span_multijpg.safetensors",
        size_mb=4,
        scale=4,
        vram_mb=600,
        arch="SPAN",
        license_note="CC-BY-4.0 (Philip Hofmann)",
        sha256="3bedff643a1ba51b12e0174ebca62649a930ae3e7b0868be9706d8659d4d32a2",
        tags=("fast", "light", "photo", "jpeg", "low-spec"),
    ),
    # --- restoration: deblur at native size (1x), not an upscaler. Pair with
    # a small factor (1-2x); the tiling path resizes its 1x tiles to the
    # requested factor.
    ModelSpec(
        key="nafnet-deblur",
        name="NAFNet Deblur (ล้างเบลอ)",
        url="https://huggingface.co/mikestealth/nafnet-models/resolve/main/NAFNet-GoPro-width32.pth",
        size_mb=66,
        scale=1,
        vram_mb=900,
        arch="NAFNet",
        license_note="MIT (megvii-model, NAFNet)",
        sha256="19394e6155d12ef6371d1d57496f87f0ec88f92bdffa27c0792690722d5d1a5c",
        tags=("restore", "deblur", "photo"),
    ),
)

BY_KEY = {m.key: m for m in CATALOG}

_EXTRA_ARCHES_DONE = False


def _ensure_extra_arches() -> None:
    """Register DAT / HAT and friends with spandrel (optional package).
    Safe to call repeatedly; models from the core set load either way."""
    global _EXTRA_ARCHES_DONE
    if _EXTRA_ARCHES_DONE:
        return
    try:
        from spandrel_extra_arches import install

        install()
    except ImportError:
        pass
    _EXTRA_ARCHES_DONE = True


class ModelError(RuntimeError):
    pass


class DownloadCancelled(Exception):
    pass


class ModelManager:
    def __init__(self, model_dir: Path):
        self.dir = Path(model_dir)
        self.dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._cache: dict[str, object] = {}

    # ---------- inventory ----------
    def installed(self) -> list[dict]:
        out = []
        for f in sorted(self.dir.glob("*.pth")) + sorted(self.dir.glob("*.safetensors")):
            spec = BY_KEY.get(_match_key(f.name))
            if spec is None:
                # file left over from a model that left the catalog — it is not
                # "installed" anything; the build strips it, the UI ignores it
                continue
            out.append(
                {
                    "file": f.name,
                    "path": str(f),
                    "size_mb": round(f.stat().st_size / 1048576, 1),
                    "spec": spec,
                }
            )
        return out

    def is_installed(self, key: str) -> bool:
        spec = BY_KEY.get(key)
        if not spec:
            return False
        return self._filename(key) is not None

    def _filename(self, key: str) -> Path | None:
        spec = BY_KEY.get(key)
        if spec is None:
            return None  # unknown key: not installed (never raise from a delete)
        for f in self.dir.iterdir():
            if f.name == spec.url.rsplit("/", 1)[-1]:
                return f
        return None

    def path_for(self, key: str) -> Path:
        f = self._filename(key)
        if f is None:
            raise ModelError(f"model not installed: {key}")
        return f

    # ---------- download ----------
    def download(self, key: str, progress_cb=None, cancel: threading.Event | None = None) -> Path:
        spec = BY_KEY.get(key)
        if spec is None:
            raise ModelError(f"unknown model: {key}")
        dest = self.dir / spec.url.rsplit("/", 1)[-1]
        tmp = dest.with_suffix(dest.suffix + ".part")
        if dest.exists():
            return dest
        req = urllib.request.Request(spec.url, headers={"User-Identifier": "phantom-upscale"})
        digest = hashlib.sha256()
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                total = int(resp.headers.get("Content-Length") or 0)
                done = 0
                with open(tmp, "wb") as fh:
                    while True:
                        if cancel is not None and cancel.is_set():
                            tmp.unlink(missing_ok=True)
                            raise DownloadCancelled(key)
                        chunk = resp.read(1 << 20)
                        if not chunk:
                            break
                        fh.write(chunk)
                        digest.update(chunk)
                        done += len(chunk)
                        if progress_cb:
                            progress_cb(done, total)
            # integrity gate: a truncated/redirected download must never be
            # treated as "installed" — it would only fail later at load time
            # with a confusing "model load failed" on the customer's machine
            if total and done != total:
                tmp.unlink(missing_ok=True)
                raise ModelError(
                    f"download incomplete for {key}: got {done} of {total} bytes — check the connection and try again"
                )
            if spec.sha256 and digest.hexdigest().lower() != spec.sha256.lower():
                tmp.unlink(missing_ok=True)
                raise ModelError(
                    f"checksum mismatch for {key} — the file arrived corrupted; download it again"
                )
            tmp.replace(dest)
        except Exception as e:
            tmp.unlink(missing_ok=True)
            if isinstance(e, DownloadCancelled):
                raise
            if isinstance(e, ModelError):
                raise
            raise ModelError(f"download failed for {key}: {e}") from e
        if dest.stat().st_size < 1024 * 1024:  # sanity: all models > 1MB
            dest.unlink(missing_ok=True)
            raise ModelError(f"downloaded file for {key} is suspiciously small")
        return dest

    def repair(self, key: str, on_event=None) -> Path:
        """Delete a damaged model file and fetch a clean copy (sha256-checked).

        Used by the Model Manager when a load failure points at corruption.
        """
        f = self._filename(key)
        if f is not None:
            self.unload(key)
            try:
                f.unlink()
            except OSError as e:
                raise ModelError(f"cannot replace {key} — close the app and try again ({e})") from e
        if on_event:
            on_event("redownloading")
        return self.download(key)

    def remove(self, key: str) -> bool:
        f = self._filename(key)
        if f:
            f.unlink()
            self._cache.pop(key, None)
            return True
        return False

    # ---------- verification ----------
    @staticmethod
    def sha256(path: Path, chunk: int = 1 << 20) -> str:
        h = hashlib.sha256()
        with open(path, "rb") as fh:
            while True:
                b = fh.read(chunk)
                if not b:
                    break
                h.update(b)
        return h.hexdigest()

    def verify(self, key: str) -> tuple[bool, str]:
        spec = BY_KEY.get(key)
        if not spec:
            return False, "unknown model"
        f = self._filename(key)
        if f is None:
            return False, "not installed"
        digest = self.sha256(f)
        if spec.sha256:
            ok = digest.lower() == spec.sha256.lower()
            return ok, digest
        # No upstream hash published: report the digest, verify structure instead.
        try:
            from spandrel import ImageModelDescriptor  # noqa: F401

            import torch

            sd = torch.load(f, map_location="cpu", weights_only=False)
            n = len(sd) if hasattr(sd, "__len__") else -1
            if n <= 0:
                return False, f"checkpoint has no tensors ({digest[:12]}…)"
            return True, digest
        except Exception as e:
            return False, f"unreadable checkpoint: {e}"

    # ---------- loading ----------
    def load(self, key: str, device: str, half: bool = False):
        """Return (model_descriptor, model). Cached per key+device."""
        cache_key = f"{key}|{device}|{half}"
        with self._lock:
            hit = self._cache.get(cache_key)
            if hit is not None:
                return hit
        path = self.path_for(key)
        try:
            import spandrel
            import torch

            _ensure_extra_arches()
            desc = spandrel.ModelLoader().load_from_file(str(path))
            model = desc.model
            model.eval()
            if half and device.startswith("cuda"):
                try:
                    model = model.half()
                except Exception:
                    model = desc.model
            model = model.to(device)
            for p in model.parameters():
                p.requires_grad_(False)
            if device.startswith("cuda"):
                try:
                    model = model.to(memory_format=torch.channels_last)
                except Exception:
                    pass
            entry = (desc, model)
        except Exception as e:
            raise ModelError(f"failed to load model {key}: {e}") from e
        with self._lock:
            self._cache[cache_key] = entry
        return entry

    def unload(self, key: str | None = None) -> None:
        with self._lock:
            if key is None:
                self._cache.clear()
            else:
                for k in [k for k in self._cache if k.startswith(key + "|")]:
                    self._cache.pop(k, None)
        try:
            import torch

            if torch.cuda.is_available():
                torch.cuda.empty_cache()
        except Exception:
            pass


def _match_key(filename: str) -> str | None:
    base = re.sub(r"\.(pth|safetensors)$", "", filename)
    for k in BY_KEY:
        if base == k or base == BY_KEY[k].url.rsplit("/", 1)[-1].rsplit(".", 1)[0]:
            return k
    return None


def metadata_path(model_dir: Path) -> Path:
    return Path(model_dir) / "catalog.json"


def write_catalog_snapshot(model_dir: Path) -> None:
    """Persist what the catalog expects, for the Model Manager UI / offline use."""
    p = metadata_path(model_dir)
    p.write_text(
        json.dumps(
            [
                {
                    "key": m.key,
                    "name": m.name,
                    "url": m.url,
                    "size_mb": m.size_mb,
                    "scale": m.scale,
                    "vram_mb": m.vram_mb,
                    "arch": m.arch,
                    "license": m.license_note,
                    "tags": list(m.tags),
                }
                for m in CATALOG
            ],
            indent=2,
        ),
        encoding="utf-8",
    )
