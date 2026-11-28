"""Print size engine: physical dimensions <-> pixels, fit/fill/crop, bleed."""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

import numpy as np

DPI_PER_INCH = 2.54  # cm per inch


class Unit(str, Enum):
    MM = "mm"
    CM = "cm"
    INCH = "in"
    PX = "px"


_UNIT_TO_CM = {
    Unit.MM: 0.1,
    Unit.CM: 1.0,
    Unit.INCH: 2.54,
}


def to_cm(value: float, unit: Unit) -> float:
    if unit is Unit.PX:
        raise ValueError("pixels are not a physical length")
    return value * _UNIT_TO_CM[unit]


def from_cm(cm: float, unit: Unit) -> float:
    if unit is Unit.PX:
        raise ValueError("pixels are not a physical length")
    return cm / _UNIT_TO_CM[unit]


def cm_to_px(cm: float, dpi: float) -> int:
    """Pixels = (Centimeters / 2.54) x DPI"""
    return int(round((cm / DPI_PER_INCH) * dpi))


def px_to_cm(px: int, dpi: float) -> float:
    return px * DPI_PER_INCH / dpi


def px_to_inch(px: int, dpi: float) -> float:
    return px / dpi


@dataclass
class PrintTarget:
    width: float
    height: float
    unit: Unit
    dpi: int

    @property
    def width_cm(self) -> float:
        return to_cm(self.width, self.unit)

    @property
    def height_cm(self) -> float:
        return to_cm(self.height, self.unit)

    @property
    def width_px(self) -> int:
        return cm_to_px(self.width_cm, self.dpi)

    @property
    def height_px(self) -> int:
        return cm_to_px(self.height_cm, self.dpi)

    @property
    def area_cm2(self) -> float:
        return self.width_cm * self.height_cm


class FitMode(str, Enum):
    FIT = "fit"
    FILL = "fill"
    CROP = "crop"
    STRETCH = "stretch"


@dataclass
class LayoutPlan:
    target_w_px: int
    target_h_px: int
    scale_x: float
    scale_y: float
    offset_x: int
    offset_y: int
    needs_more_pixels: bool
    effective_ppi: float
    source_ppi: float
    note: str


def plan_layout(
    src_w: int,
    src_h: int,
    target_w_cm: float,
    target_h_cm: float,
    dpi: int,
    mode: FitMode = FitMode.FIT,
    bleed_cm: float = 0.0,
) -> LayoutPlan:
    tw = cm_to_px(target_w_cm + 2 * bleed_cm, dpi)
    th = cm_to_px(target_h_cm + 2 * bleed_cm, dpi)
    src_ar = src_w / src_h
    tgt_ar = tw / th

    if mode is FitMode.STRETCH:
        scale_x = tw / src_w
        scale_y = th / src_h
    elif mode is FitMode.FILL:
        s = max(tw / src_w, th / src_h)
        scale_x = scale_y = s
    elif mode is FitMode.CROP:
        s = min(tw / src_w, th / src_h)
        scale_x = scale_y = s
    else:  # FIT
        s = min(tw / src_w, th / src_h)
        scale_x = scale_y = s

    out_w = max(1, int(round(src_w * scale_x)))
    out_h = max(1, int(round(src_h * scale_y)))
    offset_x = (tw - out_w) // 2
    offset_y = (th - out_h) // 2

    # pixels actually placed per inch of print
    placed_w_cm = out_w * DPI_PER_INCH / dpi
    eff_ppi = (out_w / placed_w_cm) * DPI_PER_INCH if placed_w_cm > 0 else 0.0
    source_ppi = dpi
    needs_more = out_w < tw or out_h < th

    notes = []
    if mode is FitMode.STRETCH and abs(src_ar - tgt_ar) > 0.02:
        notes.append("aspect ratio changed by stretch; shapes will distort")
    if mode is FitMode.FILL and out_w > tw:
        notes.append("image overflows frame and will be cropped")
    if needs_more and mode is FitMode.FIT:
        notes.append("image smaller than frame after fit; margins will appear")

    return LayoutPlan(
        target_w_px=tw,
        target_h_px=th,
        scale_x=scale_x,
        scale_y=scale_y,
        offset_x=offset_x,
        offset_y=offset_y,
        needs_more_pixels=needs_more,
        effective_ppi=eff_ppi,
        source_ppi=source_ppi,
        note="; ".join(notes),
    )


def common_sizes_cm() -> list[tuple[str, float, float]]:
    return [
        ("60 x 40 cm", 60.0, 40.0),
        ("100 x 60 cm", 100.0, 60.0),
        ("120 x 60 cm", 120.0, 60.0),
        ("300 x 120 cm", 300.0, 120.0),
        ("300 x 200 cm", 300.0, 200.0),
        ("362 x 211 cm", 362.0, 211.0),
    ]
