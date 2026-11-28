"""Background workers so the UI never blocks."""
from __future__ import annotations

import logging
import traceback

import numpy as np
from PySide6.QtCore import QObject, QThread, Signal

log = logging.getLogger(__name__)


class UpscaleWorker(QThread):
    progress = Signal(int, int)  # tiles done, tiles total
    finished_ok = Signal(object, object)  # (ndarray, UpscaleStats)
    failed = Signal(str)
    cancelled = Signal()

    def __init__(self, state, request):
        super().__init__()
        self.state = state
        self.request = request
        from app.ai_engine.engine import CancelToken

        self.token = CancelToken()

    def cancel(self):
        self.token.cancel()

    def run(self):
        try:
            from app.ai_engine.pipeline import upscale

            src = self.state.doc.original
            out, stats = upscale(
                src,
                self.request,
                self.state.model_manager,
                progress_cb=lambda d, t: self.progress.emit(d, t),
                cancel=self.token,
            )
            if self.token.cancelled:
                self.cancelled.emit()
                return
            self.finished_ok.emit(out, stats)
        except Exception as e:
            if self.token.cancelled or "cancel" in str(e).lower():
                self.cancelled.emit()
                return
            log.error("upscale worker failed: %s\n%s", e, traceback.format_exc())
            self.failed.emit(f"{type(e).__name__}: {e}")


class ExportWorker(QThread):
    progress = Signal(int, int)
    finished_ok = Signal(object)  # ExportReport
    failed = Signal(str)

    def __init__(self, state, export_request, array: np.ndarray):
        super().__init__()
        self.state = state
        self.req = export_request
        self.array = array

    def run(self):
        try:
            from app.export.exporter import export

            rep = export(self.array, self.req)
            self.finished_ok.emit(rep)
        except Exception as e:
            log.error("export worker failed: %s\n%s", e, traceback.format_exc())
            self.failed.emit(f"{type(e).__name__}: {e}")


class EnhanceWorker(QThread):
    """Applies the enhancement sliders to the current result."""
    finished_ok = Signal(object)
    failed = Signal(str)

    def __init__(self, state):
        super().__init__()
        self.state = state

    def run(self):
        try:
            from app.image_processing.enhance import enhance

            params = self.state.enhance_params()
            base = self.state.doc.result
            self.finished_ok.emit(enhance(base, params))
        except Exception as e:
            self.failed.emit(f"{type(e).__name__}: {e}")


class ColorWorker(QThread):
    """Converts the result to CMYK / soft proof."""
    finished_ok = Signal(object, object, object)  # (cmyk, soft_proof, gamut)
    failed = Signal(str)

    def __init__(self, state, src_profile, dst_profile, intent, bpc: bool):
        super().__init__()
        self.state = state
        self.src = src_profile
        self.dst = dst_profile
        self.intent = intent
        self.bpc = bpc

    def run(self):
        try:
            from app.color_management import icc
            from app.export.exporter import flatten_rgba_white

            img = self.state.doc.result
            # transparent stickers: flatten onto white first. Taking just the
            # RGB channels would print the junk colour stored *under* the alpha
            # as a random CMYK background ("พื้นหลังมั่วๆ").
            img = flatten_rgba_white(img)
            cmyk, _mode = icc.convert(img, self.src, self.dst, self.intent, self.bpc)
            proof = icc.soft_proof(img, self.src, self.dst, self.intent, self.bpc)
            gamut = icc.out_of_gamut_fraction(img, self.src, self.dst, self.intent, self.bpc)
            self.finished_ok.emit(cmyk, proof, gamut)
        except Exception as e:
            self.failed.emit(f"{type(e).__name__}: {e}")


class ModelDownloadWorker(QThread):
    progress = Signal(int, int)
    finished_ok = Signal(str)
    failed = Signal(str)

    def __init__(self, manager, key: str):
        super().__init__()
        self.manager = manager
        self.key = key
        self._cancelled = False

    def cancel(self):
        self._cancelled = True
        import threading

        self._ev = threading.Event()
        self._ev.set()

    def run(self):
        try:
            import threading

            ev = threading.Event()
            self._ev = ev
            if self._cancelled:
                ev.set()

            def cb(done, total):
                if self._cancelled:
                    ev.set()
                self.progress.emit(done, total)

            path = self.manager.download(self.key, progress_cb=cb, cancel=ev)
            if self._cancelled:
                self.failed.emit("cancelled")
                return
            self.finished_ok.emit(str(path))
        except Exception as e:
            from app.model_manager.manager import DownloadCancelled

            if isinstance(e, DownloadCancelled):
                self.failed.emit("cancelled")  # user-initiated — not an error
                return
            self.failed.emit(f"{type(e).__name__}: {e}")



class UpdateCheckWorker(QThread):
    """Fetches the update manifest off the main thread; never blocks startup."""

    found = Signal(object)   # UpdateInfo
    uptodate = Signal()
    failed = Signal(str)

    def __init__(self, url: str = ""):
        super().__init__()
        self.url = url

    def run(self):
        try:
            from app.core import updates

            info = updates.check(self.url)
            if info is None:
                self.uptodate.emit()
            else:
                self.found.emit(info)
        except Exception as e:
            self.failed.emit(str(e))


class UpdateDownloadWorker(QThread):
    """Downloads the new installer with progress; verifies sha256 if given."""

    progress = Signal(int, int)  # done, total (0 = unknown)
    done = Signal(object)        # Path to the downloaded installer
    failed = Signal(str)

    def __init__(self, info, dest_dir=""):
        super().__init__()
        self.info = info
        self.dest_dir = dest_dir
        self._cancel = None

    def cancel(self):
        if self._cancel is not None:
            self._cancel.set()

    def run(self):
        import threading
        from pathlib import Path

        from app.core import updates

        self._cancel = threading.Event()
        try:
            path = updates.download_installer(
                self.info,
                dest_dir=self.dest_dir or None,
                progress_cb=lambda d, t: (
                    self._cancel.is_set() or self.progress.emit(d, t)
                ),
                cancel=self._cancel,
            )
            self.done.emit(Path(path))
        except Exception as e:
            self.failed.emit(str(e))


class FaceWeightsDownloadWorker(QThread):
    """First-use download of the CodeFormer weights (188 MB), verified by sha256."""

    progress = Signal(int, int)  # done, total (0 = unknown)
    done = Signal(object)        # Path to codeformer.pth
    failed = Signal(str)

    def __init__(self):
        super().__init__()
        self._cancel = None

    def cancel(self):
        if self._cancel is not None:
            self._cancel.set()

    def run(self):
        import threading
        from pathlib import Path

        from app.ai_engine import face_restore

        self._cancel = threading.Event()
        try:
            path = face_restore.download_weights(
                progress_cb=lambda d, t: self._cancel.is_set() or self.progress.emit(d, t),
                cancel=self._cancel,
            )
            self.done.emit(Path(path))
        except Exception as e:
            self.failed.emit(str(e))
