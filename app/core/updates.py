"""Auto-update: check a small manifest JSON, compare versions, download installer.

The manifest is a static JSON file the developer hosts anywhere (shop website,
GitHub Pages, ...). Point UPDATE_MANIFEST_URL (constants.py) or the
``update_manifest_url`` setting at it:

    {
      "version": "1.1.0",
      "url": "https://host/CZ-UPSCALER-Setup-1.1.0.exe",
      "notes_th": "แก้ไข...",     (optional)
      "notes_en": "Fixes...",     (optional)
      "sha256": "hex digest of the installer"   (optional but recommended)
    }

All network calls are plain urllib so they can run inside a QThread worker
and are trivially mockable in tests. Everything fails soft: an unreachable
server must never block or crash the app.
"""
from __future__ import annotations

import hashlib
import json
import re
import tempfile
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from app.core.constants import APP_VERSION, UPDATE_MANIFEST_URL

_UA = f"CZ-UPSCALER/{APP_VERSION}"
_urlopen = urllib.request.urlopen  # module-level so tests can monkeypatch


class UpdateError(RuntimeError):
    pass


@dataclass
class UpdateInfo:
    version: str
    url: str
    notes_th: str = ""
    notes_en: str = ""
    sha256: str = ""


def parse_version(v: str) -> tuple[int, ...]:
    """'v1.2.3-beta' -> (1, 2, 3). Tolerates prefixes, spaces and missing parts."""
    m = re.search(r"\d+(?:\.\d+)*", str(v or ""))
    if not m:
        return (0,)
    return tuple(int(p) for p in m.group(0).split("."))


def is_newer(remote: str, local: str = APP_VERSION) -> bool:
    a, b = parse_version(remote), parse_version(local)
    n = max(len(a), len(b))
    a += (0,) * (n - len(a))
    b += (0,) * (n - len(b))
    return a > b


def fetch_manifest(url: str, timeout: float = 6.0) -> UpdateInfo:
    """Download + parse the manifest. Raises UpdateError on anything wrong."""
    if not url:
        raise UpdateError("no update URL configured")
    # cache-buster: raw/CDN hosts cache the JSON for minutes — a query param
    # makes every check read fresh content so customers see updates at once
    sep = "&" if "?" in url else "?"
    fetch_url = f"{url}{sep}t={int(time.time())}"
    try:
        req = urllib.request.Request(fetch_url, headers={"User-Agent": _UA})
        with _urlopen(req, timeout=timeout) as r:
            data = json.loads(r.read().decode("utf-8"))
    except UpdateError:
        raise
    except Exception as e:
        raise UpdateError(str(e)) from e
    try:
        info = UpdateInfo(
            version=str(data["version"]).strip(),
            url=str(data["url"]).strip(),
            notes_th=str(data.get("notes_th", "") or ""),
            notes_en=str(data.get("notes_en", "") or ""),
            sha256=re.sub(r"\s+", "", str(data.get("sha256", "") or "")).lower(),
        )
    except KeyError as e:
        raise UpdateError(f"manifest missing field: {e}") from e
    if not info.version or not info.url:
        raise UpdateError("manifest has empty version/url")
    return info


def check(url: str = "", timeout: float = 6.0) -> UpdateInfo | None:
    """Full check: fetch manifest, return UpdateInfo only when genuinely newer."""
    effective = url or UPDATE_MANIFEST_URL
    info = fetch_manifest(effective, timeout=timeout)
    return info if is_newer(info.version) else None


def download_file(
    url: str,
    target: str | Path,
    progress_cb=None,
    cancel=None,
    sha256: str = "",
    timeout: float = 60.0,
) -> Path:
    """Stream any file to `target` with .part handling + optional sha256 check.

    progress_cb(done_bytes, total_bytes_or_0); cancel: threading.Event."""
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_suffix(target.suffix + ".part")

    try:
        req = urllib.request.Request(url, headers={"User-Agent": _UA})
        with _urlopen(req, timeout=timeout) as r:
            total = int(r.headers.get("Content-Length") or 0)
            h = hashlib.sha256()
            done = 0
            with open(partial, "wb") as f:
                while True:
                    if cancel is not None and cancel.is_set():
                        raise UpdateError("cancelled")
                    chunk = r.read(1 << 16)
                    if not chunk:
                        break
                    f.write(chunk)
                    h.update(chunk)
                    done += len(chunk)
                    if progress_cb is not None:
                        progress_cb(done, total)
    except UpdateError:
        partial.unlink(missing_ok=True)
        raise
    except Exception as e:
        partial.unlink(missing_ok=True)
        raise UpdateError(str(e)) from e

    if sha256 and h.hexdigest() != sha256:
        partial.unlink(missing_ok=True)
        raise UpdateError("sha256 mismatch — download corrupted")

    partial.replace(target)
    return target


def download_installer(
    info: UpdateInfo,
    dest_dir: str | Path | None = None,
    progress_cb=None,
    cancel=None,
) -> Path:
    """Stream the installer to disk. Verifies sha256 when the manifest has one.

    progress_cb(done_bytes, total_bytes_or_0); cancel: threading.Event."""
    dest = Path(dest_dir) if dest_dir else Path(tempfile.gettempdir())
    name = "CZ-UPSCALER-Setup-" + re.sub(r"[^A-Za-z0-9._-]", "_", info.version) + ".exe"
    return download_file(info.url, dest / name, progress_cb, cancel, sha256=info.sha256 or "")
