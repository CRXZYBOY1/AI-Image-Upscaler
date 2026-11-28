"""Startup splash: ghost-pumpkin logo, loader bar, rotating shop tips.

Shown while torch / the AI engine loads (~10-15 s on first launch) so the
user never stares at an empty desktop. Pure eye-candy — every animation is
driven from the main thread so it keeps moving even while a worker imports.
"""
from __future__ import annotations

import time

from PySide6.QtCore import (
    QEasingCurve,
    QPoint,
    QPropertyAnimation,
    QRectF,
    Qt,
    QTimer,
)
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import (
    QGraphicsDropShadowEffect,
    QGraphicsOpacityEffect,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from app.core.constants import APP_ICON, APP_VERSION
from app.ui.theme import FONT_FAMILY
from app.core.i18n import t


class NeonBar(QWidget):
    """A slim bar with a glowing segment sweeping back and forth."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(240, 10)
        self._phase = 0.0
        self._dir = 1
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(24)

    def _tick(self):
        self._phase += 0.035 * self._dir
        if self._phase >= 1.0:
            self._phase, self._dir = 1.0, -1
        elif self._phase <= 0.0:
            self._phase, self._dir = 0.0, 1
        self.update()

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        track = QRectF(0, 2.5, self.width(), 5)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#1C1F26"))
        p.drawRoundedRect(track, 2.5, 2.5)
        # sweeping segment
        seg_w = self.width() * 0.28
        x = self._phase * (self.width() - seg_w)
        seg = QRectF(x, 0, seg_w, self.height())
        from PySide6.QtGui import QLinearGradient

        g = QLinearGradient(seg.topLeft(), seg.topRight())
        g.setColorAt(0.0, QColor(76, 141, 255, 40))
        g.setColorAt(0.5, QColor(108, 108, 255, 255))
        g.setColorAt(1.0, QColor(124, 92, 245, 40))
        p.setBrush(g)  # QBrush accepts a gradient directly (QColor(g) is invalid)
        p.drawRoundedRect(seg, 4, 4)


class SplashScreen(QWidget):
    """Frameless themed splash. Call show(), set_status(...) while loading,
    then finish() — fades out and frees itself."""

    def __init__(self):
        super().__init__(None)
        self.setWindowFlags(
            Qt.SplashScreen | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedSize(460, 560)
        self._shown_at = time.time()

        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 30, 24, 26)
        lay.setSpacing(6)

        # pumpkin logo, gently bobbing
        self._logo = QLabel()
        self._logo.setAlignment(Qt.AlignCenter)
        if APP_ICON.exists():
            self._logo.setPixmap(QPixmap(str(APP_ICON)).scaled(
                148, 148, Qt.KeepAspectRatio, Qt.SmoothTransformation
            ))
        self._logo.setFixedHeight(156)
        glow = QGraphicsDropShadowEffect(self)
        glow.setColor(QColor(38, 128, 235, 90))
        glow.setBlurRadius(34)
        self._logo.setGraphicsEffect(glow)
        lay.addWidget(self._logo)

        self._bob = QPropertyAnimation(self._logo, b"pos", self)
        self._bob.setLoopCount(-1)
        self._bob.setDuration(1500)
        self._bob.setEasingCurve(QEasingCurve.InOutSine)
        self._bob.setKeyValueAt(0.0, QPoint(0, 0))
        self._bob.setKeyValueAt(0.5, QPoint(0, -7))
        self._bob.setKeyValueAt(1.0, QPoint(0, 0))
        # start after the layout settles
        QTimer.singleShot(60, self._start_bob)

        name = QLabel("CZ-UPSCALER")
        name.setAlignment(Qt.AlignCenter)
        nf = QFont(FONT_FAMILY, 24)
        nf.setBold(True)
        nf.setLetterSpacing(QFont.AbsoluteSpacing, 2.0)
        name.setFont(nf)
        # the wordmark stays flat; the logo above carries the one authored glow
        name.setStyleSheet("color: #F2F4F7; background: transparent;")
        lay.addWidget(name)

        sub = QLabel("PRINT STUDIO")
        sub.setAlignment(Qt.AlignCenter)
        sf = QFont(FONT_FAMILY, 10)
        sf.setLetterSpacing(QFont.AbsoluteSpacing, 6.0)
        sub.setFont(sf)
        sub.setStyleSheet("color: #D8B36A; background: transparent;")
        lay.addWidget(sub)

        self._ver = QLabel()
        self._ver.setAlignment(Qt.AlignCenter)
        self._ver.setStyleSheet("color: #5F6673; font-size: 10px; background: transparent;")
        lay.addWidget(self._ver)

        lay.addSpacing(14)
        bar_row = QVBoxLayout()
        bar_row.setAlignment(Qt.AlignCenter)
        self._bar = NeonBar()
        bar_row.addWidget(self._bar)
        lay.addLayout(bar_row)

        self._status = QLabel()
        self._status.setAlignment(Qt.AlignCenter)
        self._status.setStyleSheet("color: #C6CDD8; font-size: 12px; background: transparent;")
        lay.addWidget(self._status)

        lay.addStretch(1)
        self._tip = QLabel()
        self._tip.setObjectName("Hint")
        self._tip.setAlignment(Qt.AlignCenter)
        self._tip.setWordWrap(True)
        self._tip.setMinimumHeight(44)
        # neon green + glow, same treatment as the app name above;
        # small on purpose — it's a footnote, not a headline
        self._tip.setStyleSheet("color: #9CBFFF; background: transparent; font-size: 10px; font-weight: 600;")
        lay.addWidget(self._tip)

        self._tips = [t(k) for k in ("tip_scale", "tip_alpha", "tip_face", "tip_history")]
        self._tip_idx = 0
        self._show_tip()
        self._tip_timer = QTimer(self)
        self._tip_timer.timeout.connect(self._show_tip)
        self._tip_timer.start(3200)

        self._fade = QGraphicsOpacityEffect(self)
        # frosted glass over the desktop while the engine boots
        from app.ui.effects import enable_acrylic

        enable_acrylic(self, tint_alpha=0x99)
        self._fade.setOpacity(1.0)

    # ---------------------------------------------------------------- API
    def set_status(self, text: str):
        self._status.setText(text)
        try:
            from PySide6.QtWidgets import QApplication

            QApplication.processEvents()
        except Exception:
            pass

    def set_version_text(self, text: str):
        self._ver.setText(text)

    def finish(self):
        """Hold long enough to be seen, fade out, then close."""
        remaining = max(0, 1.2 - (time.time() - self._shown_at))
        self._tip_timer.stop()
        self._bar._timer.stop()

        def _fade_out():
            self.setGraphicsEffect(self._fade)
            anim = QPropertyAnimation(self._fade, b"opacity", self)
            anim.setDuration(280)
            anim.setStartValue(1.0)
            anim.setEndValue(0.0)
            anim.finished.connect(self.close)
            anim.start()
            self._anim = anim  # keep alive

        QTimer.singleShot(int(remaining * 1000), _fade_out)

    # ---------------------------------------------------------------- internals
    def _start_bob(self):
        self._logo.move(self._logo.pos() + QPoint(0, 0))
        self._bob.setStartValue(self._logo.pos())
        self._bob.setKeyValueAt(0.5, self._logo.pos() + QPoint(0, -7))
        self._bob.setKeyValueAt(1.0, self._logo.pos())
        self._bob.start()

    def _show_tip(self):
        if self._tips:
            self._tip.setText("  " + self._tips[self._tip_idx % len(self._tips)])
            self._tip_idx += 1

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        path = QPainterPath()
        path.addRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 22, 22)
        p.fillPath(path, QColor(11, 13, 17, 205))
        p.setPen(QColor(255, 255, 255, 26))
        p.drawPath(path)


def preload_torch_blocking(app, status_cb=None) -> None:
    """Import torch in a worker thread while `app` keeps animating.

    The splash stays smooth because the heavy import happens off the main
    thread; we simply pump events until it is done."""
    import sys as _sys

    if "torch" in _sys.modules:
        return
    from PySide6.QtCore import QThread

    class _Preloader(QThread):
        def run(self):
            try:
                import torch  # noqa: F401
            except Exception:
                pass  # CPU fallback / no CUDA — detect() handles it later

    pre = _Preloader()
    pre.start()
    while pre.isRunning():
        app.processEvents()
        time.sleep(0.01)
