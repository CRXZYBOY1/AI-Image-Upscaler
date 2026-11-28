"""Native window effects: acrylic (frosted glass) blur + soft CTA glow."""
from __future__ import annotations

import ctypes
import sys

from PySide6.QtGui import QColor
from PySide6.QtWidgets import QGraphicsDropShadowEffect, QWidget


def enable_acrylic(widget: QWidget, tint_alpha: int = 0x99) -> bool:
    """Frosted-glass blur behind a translucent window (Windows 10/11).

    Uses the classic SetWindowCompositionAttribute accent policy
    (ACCENT_ENABLE_ACRYLICBLURBEHIND). The window must paint its background
    with alpha — otherwise the blur is simply invisible. Silently no-ops on
    other platforms and on failure, so callers never need a fallback.
    """
    if sys.platform != "win32":
        return False
    try:
        hwnd = int(widget.winId())

        class ACCENTPOLICY(ctypes.Structure):
            _fields_ = [
                ("AccentState", ctypes.c_int),
                ("AccentFlags", ctypes.c_int),
                ("GradientColor", ctypes.c_uint),
                ("AnimationId", ctypes.c_int),
            ]

        class WINDOWCOMPOSITIONATTRIBDATA(ctypes.Structure):
            _fields_ = [
                ("Attribute", ctypes.c_int),
                ("Data", ctypes.c_void_p),
                ("SizeOfData", ctypes.c_size_t),
            ]

        accent = ACCENTPOLICY()
        accent.AccentState = 4  # ACCENT_ENABLE_ACRYLICBLURBEHIND
        accent.AccentFlags = 2
        # GradientColor is 0xAABBGGRR (ABGR): near-black tint + chosen alpha
        accent.GradientColor = (tint_alpha << 24) | 0x000B0B0B
        data = WINDOWCOMPOSITIONATTRIBDATA()
        data.Attribute = 19  # WCA_ACCENT_POLICY
        data.Data = ctypes.cast(ctypes.byref(accent), ctypes.c_void_p)
        data.SizeOfData = ctypes.sizeof(accent)
        setter = ctypes.windll.user32.SetWindowCompositionAttribute
        setter(hwnd, ctypes.byref(data))
        return True
    except Exception:
        return False


def add_soft_glow(
    widget: QWidget,
    color: str = "#4C8DFF",
    alpha: int = 120,
    blur: int = 30,
    dy: int = 7,
) -> None:
    """Soft light pooling under a primary CTA.

    Offset downward so it reads as light from above rather than a flat halo.
    """
    eff = QGraphicsDropShadowEffect(widget)
    col = QColor(color)
    col.setAlpha(alpha)
    eff.setColor(col)
    eff.setBlurRadius(blur)
    eff.setOffset(0, dy)
    widget.setGraphicsEffect(eff)
