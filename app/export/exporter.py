"""Export engine: PNG, TIFF, PDF with real ICC embedding and verification.

Nothing here fakes a colour mode: CMYK output is a genuine LittleCMS
conversion, and every export is read back and checked.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

import numpy as np
from PIL import Image

log = logging.getLogger(__name__)


class Format(str, Enum):
    PNG = "png"
    TIFF = "tiff"
    PDF = "pdf"


def file_extension(fmt: Format) -> str:
    """Extension for saved files. TIFF ships as .tif — RIP software filters
    *.tif and cannot see .tiff files, even though the two are the same
    format (the short name is the DOS-era spelling). Writing stays
    format-explicit, so old .tiff files still open fine everywhere."""
    return "tif" if fmt is Format.TIFF else fmt.value


class ColorModeOut(str, Enum):
    RGB = "RGB"
    RGBA = "RGBA"
    CMYK = "CMYK"


@dataclass
class ExportRequest:
    path: Path
    format: Format
    color_mode: ColorModeOut = ColorModeOut.RGB
    dpi: int = 300
    icc_bytes: bytes | None = None
    icc_name: str = ""
    tiff_compression: str = "lzw"  # lzw | zip | none
    tiff_bits: int = 8  # 8 | 16
    pdf_bleed_mm: float = 3.0
    pdf_crop_marks: bool = True
    pdf_page_cm: tuple[float, float] | None = None  # physical page size
    # the size the user typed on the print page — the saved file must BE this
    # physical size. PNG/TIFF enforce it in export() (_fit_print_cm); PDF is
    # already physically exact because the page is built from cm directly.
    print_cm: tuple[float, float] | None = None
    # resolution metadata actually written (set by _fit_print_cm when the
    # pixels cannot honestly reach the chosen DPI — see that docstring)
    dpi_out: tuple[float, float] | None = None


@dataclass
class ExportReport:
    ok: bool
    path: str = ""
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    checks: dict = field(default_factory=dict)


class ExportError(RuntimeError):
    pass


def flatten_rgba_white(img: np.ndarray) -> np.ndarray:
    """RGBA -> RGB composited on white.

    Many PNGs store junk (random or black) as the colour *under* fully
    transparent pixels — it is invisible while the alpha is there, but any
    flattened output (CMYK, PDF) would print exactly that junk as the
    background. Composite with the alpha as the mask so a transparent sticker
    flattens to clean white instead of "พื้นหลังมั่วๆ".
    """
    if img.ndim != 3 or img.shape[2] != 4:
        return img
    alpha = img[..., 3:4].astype(np.float32) / 255.0
    rgb = img[..., :3].astype(np.float32)
    out = rgb * alpha + 255.0 * (1.0 - alpha)
    return np.clip(out, 0, 255).astype(np.uint8)


def _save_dpi(req: ExportRequest) -> tuple[float, float]:
    """Resolution metadata to write: the chosen DPI, or the effective DPI
    _fit_print_cm computed when the pixels cannot honestly reach it."""
    return req.dpi_out or (float(req.dpi), float(req.dpi))


def _to_pil(img: np.ndarray, mode: ColorModeOut) -> Image.Image:
    if img.ndim == 2:
        return Image.fromarray(img, "L")
    c = img.shape[2]
    if mode is ColorModeOut.RGBA:
        if c == 4:
            return Image.fromarray(img, "RGBA")
        if c == 3:
            return Image.fromarray(img, "RGB").convert("RGBA")
    if mode is ColorModeOut.CMYK:
        if c == 4:
            return Image.fromarray(img, "CMYK")
        raise ExportError("CMYK export needs a converted CMYK array")
    if c == 4:
        return Image.fromarray(img, "RGBA")
    return Image.fromarray(img, "RGB")


def export_png(img: np.ndarray, req: ExportRequest) -> ExportReport:
    rep = ExportReport(ok=False, path=str(req.path))
    try:
        pil = _to_pil(img, req.color_mode)
        save_kwargs = {"format": "PNG", "dpi": _save_dpi(req), "optimize": False}
        if req.icc_bytes:
            save_kwargs["icc_profile"] = req.icc_bytes
        pil.save(req.path, **save_kwargs)
    except Exception as e:
        rep.errors.append(str(e))
        return rep
    return verify(req, img)


def export_tiff(img: np.ndarray, req: ExportRequest) -> ExportReport:
    rep = ExportReport(ok=False, path=str(req.path))
    try:
        if req.tiff_bits == 16:
            return _export_tiff16(img, req)
        comp = {"lzw": "tiff_lzw", "zip": "tiff_deflate", "none": None}.get(req.tiff_compression, "tiff_lzw")
        pil = _to_pil(img, req.color_mode)
        save_kwargs = {"format": "TIFF", "dpi": _save_dpi(req)}
        if comp:
            save_kwargs["compression"] = comp
        if req.icc_bytes:
            save_kwargs["icc_profile"] = req.icc_bytes
        pil.save(req.path, **save_kwargs)
    except Exception as e:
        rep.errors.append(str(e))
        return rep
    return verify(req, img)


def _export_tiff16(img: np.ndarray, req: ExportRequest) -> ExportReport:
    """16-bit TIFF via tifffile.

    Pillow 13 can only construct/save 16-bit grayscale (I;16) — merging
    I;16 bands into an RGB image raises 'mode mismatch', so the old PIL
    path failed outright. tifffile writes proper 16-bit RGB(A) with DPI
    and an embedded ICC profile. Uncompressed: universally readable and
    lossless (LZW encoding of 16-bit needs the optional imagecodecs pkg).
    """
    rep = ExportReport(ok=False, path=str(req.path))
    try:
        import tifffile

        if img.dtype == np.uint8:
            a16 = img.astype(np.uint16) * 257
        elif img.dtype.kind == "f":
            a16 = (np.clip(img, 0.0, 1.0) * 65535.0 + 0.5).astype(np.uint16)
        else:
            a16 = np.clip(img, 0, 65535).astype(np.uint16)
        if req.color_mode is ColorModeOut.CMYK and img.ndim == 3 and img.shape[2] == 4:
            # honest limit: encoders here handle 16-bit CMYK poorly
            raise ExportError("16-bit CMYK TIFF is not supported by the available encoder")
        sx, sy = _save_dpi(req)
        kwargs = dict(resolution=(sx, sy, "INCH"))
        if req.icc_bytes:
            kwargs["extratags"] = [(34675, 1, len(req.icc_bytes), req.icc_bytes, True)]
        if img.ndim == 2:
            tifffile.imwrite(req.path, a16, photometric="minisblack", **kwargs)
        elif img.shape[2] == 4:
            tifffile.imwrite(req.path, a16, photometric="rgb", planarconfig="contig", **kwargs)
        else:
            tifffile.imwrite(req.path, a16[..., :3], photometric="rgb", planarconfig="contig", **kwargs)
        rep.checks["bits"] = 16
    except Exception as e:
        rep.errors.append(str(e))
        return rep
    return verify(req, img)


def export_pdf(img: np.ndarray, req: ExportRequest) -> ExportReport:
    """Physical-size PDF built directly with pikepdf.

    Pillow's PDF writer always uses DCTDecode (JPEG), which is lossy and
    unacceptable for print. Here the image is embedded as FlateDecode
    (lossless) with an ICCBased colour space, and the page size is derived
    from pixels / DPI so the physical dimensions are exact.
    """
    rep = ExportReport(ok=False, path=str(req.path))
    try:
        import io

        import pikepdf
        from PIL import Image

        pil = _to_pil(img, req.color_mode if req.color_mode is not ColorModeOut.RGBA else ColorModeOut.RGB)
        if req.color_mode is ColorModeOut.RGBA:
            bg = Image.new("RGB", pil.size, (255, 255, 255))
            try:
                bg.paste(pil, mask=pil.split()[-1])
            except Exception:
                bg.paste(pil)
            pil = bg
            rep.warnings.append("PDF flattened RGBA onto white; PDF does not carry transparency")

        # physical size: trim box (+bleed) when a page size is given, else the
        # image's own size at the export DPI
        bleed_cm = req.pdf_bleed_mm / 10.0
        if req.pdf_page_cm:
            trim_w_cm, trim_h_cm = req.pdf_page_cm
        else:
            trim_w_cm = pil.width / req.dpi * 2.54
            trim_h_cm = pil.height / req.dpi * 2.54
        img_w_cm = trim_w_cm + 2 * bleed_cm
        img_h_cm = trim_h_cm + 2 * bleed_cm
        w_pt = img_w_cm / 2.54 * 72.0
        h_pt = img_h_cm / 2.54 * 72.0

        arr = np.asarray(pil)
        if arr.ndim == 2:
            arr = arr[..., None]
        n = arr.shape[2]
        raw = np.ascontiguousarray(arr).tobytes()

        pdf = pikepdf.new()
        page = pdf.add_blank_page(page_size=(w_pt, h_pt))

        icc_stream = pdf.make_stream(req.icc_bytes) if req.icc_bytes else None
        if req.color_mode is ColorModeOut.CMYK:
            alt = pikepdf.Name("/DeviceCMYK")
        else:
            alt = pikepdf.Name("/DeviceRGB")
        if icc_stream is not None:
            icc_dict = pdf.make_indirect(
                pikepdf.Dictionary(N=n, Alternate=alt, Stream=icc_stream)
            )
            cs = pdf.make_indirect(pikepdf.Array([pikepdf.Name("/ICCBased"), icc_dict]))
        else:
            cs = alt
            if req.color_mode is ColorModeOut.CMYK:
                rep.warnings.append("no ICC profile embedded; CMYK is untagged DeviceCMYK")

        samples = pdf.make_stream(raw)
        samples.Filter = pikepdf.Name("/FlateDecode")
        xobj = pdf.make_indirect(
            pikepdf.Dictionary(
                Type=pikepdf.Name("/XObject"),
                Subtype=pikepdf.Name("/Image"),
                Width=pil.width,
                Height=pil.height,
                ColorSpace=cs,
                BitsPerComponent=8,
                Filter=pikepdf.Name("/FlateDecode"),
                Stream=samples,
            )
        )

        # image is centered in the bleed-extended page; it fills the trim box
        # plus bleed, so it is drawn at the full page size minus nothing.
        inner_w_pt = w_pt
        inner_h_pt = h_pt
        parts = [f"q {inner_w_pt:.4f} 0 0 {inner_h_pt:.4f} 0 0 cm /Im0 Do Q"]
        if req.pdf_crop_marks:
            parts.append("q " + _crop_marks(w_pt, h_pt) + " Q")
        page.Resources = pikepdf.Dictionary(XObject=pikepdf.Dictionary(Im0=xobj))
        page.Contents = pdf.make_stream(" ".join(parts).encode("ascii"))

        req.path.parent.mkdir(parents=True, exist_ok=True)
        pdf.save(str(req.path))
    except Exception as e:
        rep.errors.append(f"{type(e).__name__}: {e}")
        return rep
    return verify(req, img)


def _crop_marks(w_pt: float, h_pt: float) -> str:
    """Trim marks just outside the trim box (page is trim + bleed)."""
    m = 14.0
    parts = []
    for (cx, cy) in [(0, 0), (w_pt, 0), (0, h_pt), (w_pt, h_pt)]:
        sx = -m if cx > w_pt / 2 else m
        sy = -m if cy > h_pt / 2 else m
        parts.append(f"{cx} {cy} m {cx + sx} {cy} l S")
        parts.append(f"{cx} {cy} m {cx} {cy + sy} l S")
    return f"0.5 w 0.5 0.5 0.5 RG {' '.join(parts)}"


# ---------------------------------------------------------------- verification


def verify(req: ExportRequest, source_img: np.ndarray | None = None) -> ExportReport:
    """Read the exported file back and confirm dimensions, mode, ICC, DPI."""
    rep = ExportReport(ok=False, path=str(req.path))
    p = Path(req.path)
    if not p.exists() or p.stat().st_size == 0:
        rep.errors.append("file was not written")
        return rep
    rep.checks["size_bytes"] = p.stat().st_size
    try:
        if req.format is Format.PDF:
            return _verify_pdf(p, req, rep)
        with Image.open(p) as im:
            im.load()
            rep.checks["pixels"] = f"{im.width}x{im.height}"
            rep.checks["mode"] = im.mode
            rep.checks["dpi"] = im.info.get("dpi")
            icc = im.info.get("icc_profile")
            rep.checks["icc_embedded"] = bool(icc)
            rep.checks["icc_bytes"] = len(icc) if icc else 0
            if req.color_mode is ColorModeOut.CMYK and im.mode != "CMYK":
                rep.errors.append(f"expected CMYK, file is {im.mode}")
            if req.color_mode in (ColorModeOut.RGB, ColorModeOut.RGBA) and im.mode not in ("RGB", "RGBA"):
                rep.errors.append(f"expected RGB(A), file is {im.mode}")
            if req.icc_bytes and not icc:
                rep.errors.append("ICC profile missing from export")
            dpi = im.info.get("dpi")
            want_dpi = req.dpi_out or (float(req.dpi), float(req.dpi))
            if dpi and abs(dpi[0] - want_dpi[0]) > 1:
                rep.warnings.append(f"DPI in file ({dpi[0]}) differs from requested ({want_dpi[0]})")
            if req.dpi_out and min(req.dpi_out) + 1 < req.dpi:
                # pixels below the print target (6x cap on giant sheets): the
                # physical size is still exact because the metadata carries
                # the effective DPI — the density is just below the request
                eff = min(req.dpi_out)
                rep.checks["effective_dpi"] = f"{eff:.0f}"
                rep.warnings.append(
                    f"print target unreachable at chosen DPI; file kept at {eff:.0f} DPI effective"
                )
            if source_img is not None:
                sh, sw = source_img.shape[:2]
                if (im.width, im.height) != (sw, sh):
                    rep.errors.append(f"dimension mismatch: {im.width}x{im.height} vs {sw}x{sh}")
    except Exception as e:
        rep.errors.append(f"verification read failed: {e}")
        return rep
    rep.ok = not rep.errors
    return rep


def _verify_pdf(p: Path, req: ExportRequest, rep: ExportReport) -> ExportReport:
    try:
        import pikepdf

        with pikepdf.open(p) as pdf:
            if len(pdf.pages) != 1:
                rep.errors.append(f"expected 1 page, got {len(pdf.pages)}")
            page = pdf.pages[0]
            mb = page.MediaBox
            w_pt = float(mb[2]) - float(mb[0])
            h_pt = float(mb[3]) - float(mb[1])
            rep.checks["page_pt"] = f"{w_pt:.2f}x{h_pt:.2f}"
            rep.checks["page_cm"] = f"{w_pt / 72 * 2.54:.2f}x{h_pt / 72 * 2.54:.2f}"
            rep.checks["page_in"] = f"{w_pt / 72:.3f}x{h_pt / 72:.3f}"
            if req.pdf_page_cm:
                want_w = (req.pdf_page_cm[0] + req.pdf_bleed_mm / 10.0 * 2) / 2.54 * 72.0
                want_h = (req.pdf_page_cm[1] + req.pdf_bleed_mm / 10.0 * 2) / 2.54 * 72.0
                if abs(w_pt - want_w) > 1.0 or abs(h_pt - want_h) > 1.0:
                    rep.errors.append(
                        f"page size {w_pt / 72 * 2.54:.1f}x{h_pt / 72 * 2.54:.1f} cm "
                        f"!= requested {req.pdf_page_cm[0]:.1f}x{req.pdf_page_cm[1]:.1f} cm"
                    )
            # image resolution inside the PDF (pixels per printed inch)
            for name, xo in (page.Resources.get("/XObject") or {}).items():
                iw = int(xo.get("/Width", 0))
                ih = int(xo.get("/Height", 0))
                if iw and ih and w_pt > 0 and h_pt > 0:
                    eff_dpi = iw / (w_pt / 72.0)
                    rep.checks["effective_dpi"] = f"{eff_dpi:.0f}"
            xobjs = page.Resources.get("/XObject") if "/XObject" in page.Resources else None
            if not xobjs:
                rep.errors.append("no image embedded in PDF page")
            else:
                for name, xo in xobjs.items():
                    rep.checks[f"image{name}"] = {
                        "width": int(xo.get("/Width", 0)),
                        "height": int(xo.get("/Height", 0)),
                        "bpc": int(xo.get("/BitsPerComponent", 0)),
                        "colorspace": str(xo.get("/ColorSpace", "")),
                        "icc": "/ICCBased" in str(xo.get("/ColorSpace", "")),
                    }
                    if req.color_mode is ColorModeOut.CMYK:
                        if "DeviceCMYK" not in str(xo.get("/ColorSpace", "")) and "/ICCBased" not in str(
                            xo.get("/ColorSpace", "")
                        ):
                            rep.errors.append("PDF image is not CMYK")
    except Exception as e:
        rep.errors.append(f"PDF verification failed: {e}")
        return rep
    rep.ok = not rep.errors
    return rep


def _resolve_print_dpi(img: np.ndarray, req: ExportRequest) -> None:
    """Make the saved file physically the size the user typed (print_cm).

    PNG/TIFF carry their physical size in the resolution metadata — the
    printed size is pixels / DPI, never pixels alone. The upscaled pixels
    rarely equal the print target exactly (small targets clamp to the source
    "enhance in place", giant sheets cap at 6x, explicit scales multiply),
    so writing the chosen DPI blindly made a 128 px file measure 2.17 cm
    instead of the 2.0 cm the shop typed.

    Fix WITHOUT touching a single pixel: keep everything the pipeline
    produced and record the DPI that makes the file measure exactly print_cm
    (per axis, so width AND height are exact even with an odd aspect).
    Resampling down to the target here would destroy real pixels — a 4x
    explicit-scale job exported against a tiny prefilled print size was
    squashed back to the target pixel count. More pixels than the chosen
    DPI needs is a bonus, not a defect; fewer pixels (6x cap) gets an
    honest warning in verify().
    """
    cm_w, cm_h = req.print_cm
    inch_w, inch_h = cm_w / 2.54, cm_h / 2.54
    if inch_w <= 0 or inch_h <= 0:
        return
    h, w = img.shape[:2]
    eff_x, eff_y = w / inch_w, h / inch_h
    # within rounding of the chosen DPI -> write the chosen value as-is
    if abs(eff_x - req.dpi) > 0.5 or abs(eff_y - req.dpi) > 0.5:
        req.dpi_out = (eff_x, eff_y)


def export(img: np.ndarray, req: ExportRequest) -> ExportReport:
    req.path = Path(req.path)
    req.path.parent.mkdir(parents=True, exist_ok=True)
    if req.format is not Format.PDF and req.print_cm:
        # enforce the physical size the user typed (PDF pages are built
        # from cm directly and are already exact)
        _resolve_print_dpi(img, req)
    if req.format is Format.PNG:
        return export_png(img, req)
    if req.format is Format.TIFF:
        return export_tiff(img, req)
    if req.format is Format.PDF:
        return export_pdf(img, req)
    raise ExportError(f"unsupported format: {req.format}")
