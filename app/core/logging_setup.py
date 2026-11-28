"""Structured logging: console + rotating file."""
from __future__ import annotations

import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

from app.core.constants import APP_ID

_CONFIGURED = False


def setup_logging(level: int = logging.INFO) -> Path:
    global _CONFIGURED
    import os

    base = Path(os.environ.get("APPDATA") or Path.home()) / APP_ID / "logs"
    base.mkdir(parents=True, exist_ok=True)
    logfile = base / "phantom.log"

    root = logging.getLogger()
    root.setLevel(level)
    if not _CONFIGURED:
        fmt = logging.Formatter(
            "%(asctime)s %(levelname)-7s [%(name)s] %(message)s", "%Y-%m-%d %H:%M:%S"
        )
        fh = RotatingFileHandler(logfile, maxBytes=5 * 1024 * 1024, backupCount=3, encoding="utf-8")
        fh.setFormatter(fmt)
        root.addHandler(fh)
        sh = logging.StreamHandler(sys.stderr)
        sh.setFormatter(fmt)
        sh.setLevel(logging.WARNING)
        root.addHandler(sh)
        _CONFIGURED = True
    return logfile
