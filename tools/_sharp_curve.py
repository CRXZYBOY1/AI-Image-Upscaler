"""Does our LAST sharpening leave crispness on the table for lettering?

The letterform bench showed which MODEL is crispest. This one runs the app's
own production pipeline (sign preset: model -> detail enhance -> text
protection -> final DPI-scaled unsharp) and sweeps that last sharpening across
several strengths and DPIs, measuring each output against the sharp original:

  edge_px   median 10->90% transition width across strong edges; SMALLER = crisper
  halo %    overshoot past the edge ends as a share of the step; SMALLER = no glow
  psnr      fidelity to the sharp original

Reading it: find the setting where edge_px stops shrinking and halo% starts
climbing — that is the sweet spot. Everything past it is glow, not sharpness.

Run: .venv/Scripts/python.exe tools/_sharp_curve.py
"""
from __future__ import annotations

import copy
import sys
from pathlib import Path

sys.path.insert(0, ".")

import cv2
import numpy as np

from app.ai_engine.engine import Mode, ModelRunner, UpscaleRequest, cv2_resize_to
from app.ai_engine.pipeline import upscale
from app.core.presets import BY_KEY, enhance_params
from app.model_manager.manager import ModelManager
from tools._text_sharp_bench import degrade, edge_metrics, letterform_board, psnr, sharpness, strip

OUT = Path("build/_text_sharp")
MODELS = ("realesrnet-x4plus", "swinir-realsr-x4", "4xnomosuni-span")
SETTINGS = [(150, 0.0), (150, 0.2), (150, 0.4), (150, 0.6), (150, 0.8), (150, 1.0), (300, 0.4)]
TARGET_DPI = 150  # a 30 cm banner at 150 dpi is the everyday shop case


def run(board: np.ndarray, src: np.ndarray, key: str, dpi: int, out_sh: float):
    from app.model_manager.manager import ModelManager

    mgr = ModelManager(Path("assets/models"))
    enh = copy.copy(enhance_params(BY_KEY["sign"]))
    enh.output_sharpen = out_sh
    enh.output_dpi = dpi if out_sh > 0 else 0
    req = UpscaleRequest(
        factor=4,
        mode=Mode.PRINT,
        model_key=key,
        ai_strength=1.0,
        text_protection=True,
        enhance=enh,
    )
    out, stats = upscale(src, req, mgr)
    return out, stats


def main():
    board = letterform_board()
    src = degrade(board, 4)
    tgt = (src.shape[1] * 4, src.shape[0] * 4)
    lanczos = cv2_resize_to(src, *tgt)
    print(f"letterform board {board.shape[1]}x{board.shape[0]}  customer file {src.shape[1]}x{src.shape[0]}")
    print(f"{'model':<22}{'dpi':>5}{'out_sh':>8}{'sharp':>9}{'edge_px':>9}{'halo%':>8}{'psnr':>8}")
    best = {}
    for key in MODELS:
        for dpi, out_sh in SETTINGS:
            out, stats = run(board, src, key, dpi, out_sh)
            out = cv2_resize_to(out, *tgt)
            w_px, halo, n = edge_metrics(board, out)
            print(
                f"  {key:<20}{dpi:>5d}{out_sh:>8.1f}{sharpness(out):>9.1f}{w_px:>9.2f}"
                f"{halo:>8.1f}{psnr(out, board):>8.2f}   [{stats.model_used}]"
            )
            # keep the crop of each model's own shipped setting + its sharpest clean one
            if out_sh == BY_KEY["sign"].output_sharpen and dpi == TARGET_DPI:
                best[key] = (out, f"{key} shipped 0.4")
    items = [("Lanczos 4x", lanczos), ("sharp original", board)]
    items += [(v[1], v[0]) for k, v in best.items() if k in MODELS]
    h, w = board.shape[:2]
    strip(items, OUT / "letterform_pipeline.png", crop=(int(w * 0.02), int(h * 0.22), int(w * 0.52), int(h * 0.72)))
    print("\nedge_px stops shrinking where the halo% starts climbing -> the shipped setting should sit just before that.")


if __name__ == "__main__":
    main()
