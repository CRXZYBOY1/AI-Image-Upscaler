"""Hand-drawn SVG icon set (24x24, 1.8px stroke).

Emoji depended on the OS emoji font and read as "AI-made": mixed colours,
mixed weights, no alignment. These icons share one stroke width, one grid and
one corner radius, and are tinted from the palette — the same system used by
professional desktop tools. Rendered through QtSvg, no external assets.
"""
from __future__ import annotations

from PySide6.QtCore import QByteArray, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap

_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
    'stroke="{color}" stroke-width="{stroke}" stroke-linecap="round" '
    'stroke-linejoin="round">{body}</svg>'
)

# stroke-only bodies on a 24x24 grid
_BODIES: dict[str, str] = {
    "bolt": '<path d="M13 2.5 4.8 13.4h5.8L10.4 21.5l8.8-11.2h-6L13 2.5z"/>',
    "image": (
        '<rect x="3" y="4.5" width="18" height="15" rx="2"/>'
        '<circle cx="8.6" cy="9.6" r="1.6"/>'
        '<path d="M21 15.5l-4.4-4.4L7.8 19.5"/>'
    ),
    "ruler": (
        '<path d="M3.2 17.4 17.4 3.2l3.4 3.4L6.6 20.8l-3.4-3.4z"/>'
        '<path d="M7.2 13.4l2 2M10.6 10l2 2M14 6.6l2 2"/>'
    ),
    "palette": (
        '<path d="M12 3a9 9 0 1 0 0 18h1.1a1.8 1.8 0 0 0 1.8-1.8v-.6a1.8 1.8 0 0 1 '
        '1.8-1.8h1.5A3.8 3.8 0 0 0 22 13 9.8 9.8 0 0 0 12 3z"/>'
        '<circle cx="7.6" cy="10.2" r="0.9" fill="{color}" stroke="none"/>'
        '<circle cx="10.4" cy="7.2" r="0.9" fill="{color}" stroke="none"/>'
        '<circle cx="14.4" cy="7.4" r="0.9" fill="{color}" stroke="none"/>'
        '<circle cx="16.8" cy="10.6" r="0.9" fill="{color}" stroke="none"/>'
    ),
    "upload": '<path d="M12 16V4.5M7.5 9 12 4.5 16.5 9M4.5 20h15"/>',
    "cpu": (
        '<rect x="7" y="7" width="10" height="10" rx="1.5"/>'
        '<path d="M9.5 2.8v3M14.5 2.8v3M9.5 18.2v3M14.5 18.2v3'
        'M2.8 9.5h3M2.8 14.5h3M18.2 9.5h3M18.2 14.5h3"/>'
    ),
    "gear": (
        '<circle cx="12" cy="12" r="3.1"/>'
        '<path d="M12 2.6v2.8M12 18.6v2.8M2.6 12h2.8M18.6 12h2.8'
        'M5.4 5.4l2 2M16.6 16.6l2 2M18.6 5.4l-2 2M7.4 16.6l-2 2"/>'
    ),
    "clock": '<circle cx="12" cy="12" r="8.4"/><path d="M12 7.6V12l3.1 1.9"/>',
    "megaphone": (
        '<path d="M4 10.2v3.6a1 1 0 0 0 1 1h2l9 5V4.2l-9 5H5a1 1 0 0 0-1 1z"/>'
        '<path d="M8 15v3.4a1.5 1.5 0 0 0 3 0V16"/>'
    ),
    "tag": (
        '<path d="M20.6 13.4l-7.2 7.2a2 2 0 0 1-2.8 0L3 13V3h10l7.6 7.6a2 2 0 0 1 0 2.8z"/>'
        '<circle cx="7.6" cy="7.6" r="1.3"/>'
    ),
    "folder": (
        '<path d="M3.5 6.5a1.5 1.5 0 0 1 1.5-1.5h4l2 2.2h7.5a1.5 1.5 0 0 1 1.5 1.5v9a1.5 '
        '1.5 0 0 1-1.5 1.5H5a1.5 1.5 0 0 1-1.5-1.5v-11z"/>'
    ),
    "x": '<path d="M6.2 6.2l11.6 11.6M17.8 6.2L6.2 17.8"/>',
    "eye": (
        '<path d="M2.6 12S6.1 5.6 12 5.6 21.4 12 21.4 12s-3.5 6.4-9.4 6.4S2.6 12 2.6 12z"/>'
        '<circle cx="12" cy="12" r="2.6"/>'
    ),
    "split": '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M12 5v14"/>',
    "sparkle": (
        '<path d="M11 3.4l1.7 5 5 1.7-5 1.7-1.7 5-1.7-5-5-1.7 5-1.7 1.7-5z"/>'
        '<path d="M18.9 14.8l.8 2.3 2.3.8-2.3.8-.8 2.3-.8-2.3-2.3-.8 2.3-.8.8-2.3z"/>'
    ),
    "camera": (
        '<path d="M4 7h3l2-3h6l2 3h3a1 1 0 0 1 1 1v11a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V8a1 1 0 0 1 1-1z"/>'
        '<circle cx="12" cy="13.4" r="3.4"/>'
    ),
}

NAMES = tuple(_BODIES)

_CACHE: dict[tuple, QPixmap] = {}


def icon_pixmap(name: str, color: str = "#E9E9E9", size: int = 24, stroke: float = 1.8) -> QPixmap:
    """Render one icon at `size` px, tinted `color` (hex)."""
    from PySide6.QtSvg import QSvgRenderer

    key = (name, color, size, stroke)
    cached = _CACHE.get(key)
    if cached is not None and not cached.isNull():
        return cached
    body = _BODIES[name].replace("{color}", color)
    svg = _SVG.format(color=color, stroke=stroke, body=body)
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    renderer.render(p)
    p.end()
    _CACHE[key] = pm
    return pm


def icon(name: str, color: str = "#E9E9E9", size: int = 24) -> QIcon:
    return QIcon(icon_pixmap(name, color, size))
