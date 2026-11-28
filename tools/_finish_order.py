"""End-to-end finishing check: the real pipeline, before/after the finishing
reorder. Run it before the change and after; the tables must show the no-GAN
lettering/photo rows holding (or improving) and the GAN rows not regressing.

Run: .venv/Scripts/python.exe tools/_finish_order.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, ".")

import cv2
import numpy as np

from app.ai_engine.engine import Mode, UpscaleRequest, cv2_resize_to
from app.ai_engine.pipeline import upscale
from app.core.presets import BY_KEY, enhance_params
from app.model_manager.manager import ModelManager
from tools._natural_bench import chroma_psnr
from tools._text_sharp_bench import degrade, edge_metrics, letterform_board, photo_like, psnr, sharpness

BOARDS = (("letterform_sign", letterform_board()), ("photo_proxy", photo_like()))
MODELS = ("realesrnet-x4plus", "realesr-general-x4v3")  # no-GAN hot path + GAN guard


def main():
    for name, gt in BOARDS:
        src = degrade(gt, 4)
        print(f"\n===== {name} =====  src {src.shape[1]}x{src.shape[0]}")
        print(f"  {'model':<24}{'sharp':>9}{'edge_px':>9}{'halo%':>8}{'psnr':>8}{'chroma':>8}")
        for key in MODELS:
            mgr = ModelManager(Path("assets/models"))
            req = UpscaleRequest(
                factor=4,
                mode=Mode.PRINT,
                model_key=key,
                ai_strength=1.0,
                text_protection=True,
                enhance=enhance_params(BY_KEY["sign"]),
            )
            req.enhance.output_dpi = 300.0  # the UI fills this from the print panel
            out, stats = upscale(src, req, mgr)
            out = cv2_resize_to(out, gt.shape[1], gt.shape[0])
            w_px, halo, _n = edge_metrics(gt, out)
            warns = "  [" + "; ".join(stats.warnings) + "]" if stats.warnings else ""
            print(
                f"  {key:<24}{sharpness(out):>9.1f}{w_px:>9.2f}{halo:>8.1f}"
                f"{psnr(out, gt):>8.2f}{chroma_psnr(out, gt):>8.2f}{warns}"
            )


if __name__ == "__main__":
    main()
