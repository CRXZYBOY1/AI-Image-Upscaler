"""Where do the app's luma passes diverge from the bench's luma session?

The bench's YCrCb session measured halo 1.3% on the photo board, but the
reworked app functions (same math, uint8 between passes) measured 3.6%.
This bisects pass by pass: after every stage, print the halo of each path
and the pixel diff between them.

Run: .venv/Scripts/python.exe tools/_luma_bisect.py
"""
from __future__ import annotations

import copy
import sys
from pathlib import Path

sys.path.insert(0, ".")

import cv2
import numpy as np

import app.image_processing.enhance as enh
from app.ai_engine.engine import Mode, UpscaleRequest, cv2_resize_to
from app.ai_engine.pipeline import upscale
from app.core.presets import BY_KEY, enhance_params
from app.model_manager.manager import ModelManager
from tools._natural_bench import _edge_mask_gray, _dpi_sigma, chroma_psnr
from tools._text_sharp_bench import degrade, edge_metrics, photo_like, psnr, sharpness

MODEL = "realesrnet-x4plus"
DPI = 300.0


def run_pipeline(src):
    mgr = ModelManager(Path("assets/models"))
    e = copy.copy(enhance_params(BY_KEY["sign"]))
    e.sharpen = 0.0
    e.edge_enhance = 0.0
    e.output_sharpen = 0.0
    e.output_dpi = 0.0
    req = UpscaleRequest(factor=4, mode=Mode.PRINT, model_key=MODEL, ai_strength=1.0, text_protection=True, enhance=e)
    out, _ = upscale(src, req, mgr)
    return out


def report(tag, img, gt):
    out = cv2_resize_to(img, gt.shape[1], gt.shape[0])
    w_px, halo, _ = edge_metrics(gt, out)
    print(f"  {tag:<28} sharp {sharpness(out):>8.1f}  edge {w_px:>5.2f}  halo {halo:>5.1f}  "
          f"psnr {psnr(out, gt):>6.2f}  chroma {chroma_psnr(out, gt):>6.2f}")


def main():
    gt = photo_like()
    src = degrade(gt, 4)
    pre = run_pipeline(src)
    p = enhance_params(BY_KEY["sign"])
    a_edge, a_sharp, a_out = p.edge_enhance, p.sharpen, p.output_sharpen
    skin = p.skin_protect
    print(f"photo board  amounts edge {a_edge} / sharp {a_sharp} / out {a_out} / skin {skin}")
    report("pre (no finishing)", pre, gt)

    # path A: bench luma session (float Y throughout)
    ycrcb = cv2.cvtColor(pre, cv2.COLOR_RGB2YCrCb)
    y = ycrcb[..., 0].astype(np.float32)
    skin_m = enh._skin_mask(pre) * skin + (1 - skin)
    blur = cv2.GaussianBlur(y, (0, 0), 1.0)
    diff = y - blur
    g = np.clip(np.abs(diff) / (np.abs(diff).max() + 1e-6) * 3.0, 0, 1)
    y = y + diff * a_edge * g
    report("A pass1 (float session)", cv2.cvtColor(cv2.merge([np.clip(y, 0, 255).astype(np.uint8), ycrcb[..., 1], ycrcb[..., 2]]), cv2.COLOR_YCrCb2RGB), gt)
    blur = cv2.GaussianBlur(y, (0, 0), 1.0)
    diff = y - blur
    m = _edge_mask_gray(y)[..., 0] * skin_m[..., 0]
    y = y + diff * a_sharp * m
    blur = cv2.GaussianBlur(y, (0, 0), _dpi_sigma())
    diff = y - blur
    m = _edge_mask_gray(y, floor=0.1)[..., 0]
    y = np.clip(y + diff * a_out * m, 0, 255)
    ycrcb[..., 0] = (y + 0.5).astype(np.uint8)
    a_out_img = cv2.cvtColor(ycrcb, cv2.COLOR_YCrCb2RGB)
    report("A full (bench luma)", a_out_img, gt)

    # path B: app functions, step by step
    b1 = enh._edge_enhance(pre, a_edge)
    report("B pass1 (app edge_enhance)", b1, gt)
    b2 = enh._sharpen(b1, a_sharp, skin)
    report("B pass2 (app _sharpen)", b2, gt)
    b3 = enh.output_sharpen(b2, DPI, a_out)
    report("B full (app functions)", b3, gt)
    print(f"  full max|A-B| px = {np.abs(a_out_img.astype(np.int16) - b3.astype(np.int16)).max()}")

    # path E: fuse passes 1+2 in one float luma session (what production can
    # do — output_sharpen must stay a separate pass behind the protections),
    # quantise once, then pass 3
    g = cv2.cvtColor(pre, cv2.COLOR_RGB2GRAY).astype(np.float32)
    skin_m = enh._skin_mask(pre) * skin + (1 - skin)
    delta = np.zeros_like(g)
    blur = cv2.GaussianBlur(g, (0, 0), 1.0)
    d = g - blur
    gate = np.clip(np.abs(d) / (np.abs(d).max() + 1e-6) * 3.0, 0, 1)
    delta += d * a_edge * gate
    g2 = g + delta
    blur = cv2.GaussianBlur(g2, (0, 0), 1.0)
    d = g2 - blur
    m = _edge_mask_gray(g2)[..., 0] * skin_m[..., 0]
    delta += d * a_sharp * m
    fused = np.clip(pre.astype(np.float32) + delta[..., None], 0, 255).astype(np.uint8)
    report("E = fused 1+2, quantise", fused, gt)
    e3 = enh.output_sharpen(fused, DPI, a_out)
    report("E full (E + out_sharpen)", e3, gt)

    # path D: bench session but quantise Y to uint8 after each pass
    ycrcb = cv2.cvtColor(pre, cv2.COLOR_RGB2YCrCb)
    y = ycrcb[..., 0].astype(np.float32)
    blur = cv2.GaussianBlur(y, (0, 0), 1.0)
    diff = y - blur
    g = np.clip(np.abs(diff) / (np.abs(diff).max() + 1e-6) * 3.0, 0, 1)
    y = np.clip(y + diff * a_edge * g, 0, 255).astype(np.uint8).astype(np.float32)
    blur = cv2.GaussianBlur(y, (0, 0), 1.0)
    diff = y - blur
    m = _edge_mask_gray(y)[..., 0] * skin_m[..., 0]
    y = np.clip(y + diff * a_sharp * m, 0, 255).astype(np.uint8).astype(np.float32)
    blur = cv2.GaussianBlur(y, (0, 0), _dpi_sigma())
    diff = y - blur
    m = _edge_mask_gray(y, floor=0.1)[..., 0]
    y = np.clip(y + diff * a_out * m, 0, 255)
    ycrcb[..., 0] = (y + 0.5).astype(np.uint8)
    report("D = A with uint8 rounds", cv2.cvtColor(ycrcb, cv2.COLOR_YCrCb2RGB), gt)


if __name__ == "__main__":
    main()
