"""Generate branded Inno Setup wizard images (dark neon theme).

- wizard_banner.bmp : large left banner on Welcome/Finished pages (2x for DPI)
- wizard_small.bmp  : small top-right logo on every page (2x)
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "build" / "installer"
OUT.mkdir(exist_ok=True)

BG = (11, 14, 12)        # #0B0E0C app backdrop
PANEL = (16, 20, 17)
GREEN = (163, 255, 101)  # #A3FF65
PURPLE = (157, 123, 255)  # #9D7BFF
BORDER = (34, 48, 40)    # #223028
MUTED = (92, 102, 96)

XB = ROOT / "assets" / "fonts" / "LINESeedSansTH_XBd.ttf"
BD = ROOT / "assets" / "fonts" / "LINESeedSansTH_Bd.ttf"
LOGO = ROOT / "assets" / "app_icon.png"


def radial_glow(w: int, h: int, cx: float, cy: float, r: float, color, peak: int):
    """Soft radial glow as an RGBA overlay."""
    glow = Image.new("L", (w, h), 0)
    gd = ImageDraw.Draw(glow)
    steps = 60
    for i in range(steps, 0, -1):
        rr = r * i / steps
        a = int(peak * (1 - i / steps) ** 2)
        gd.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=a)
    layer = Image.new("RGBA", (w, h), color + (0,))
    layer.putalpha(glow)
    return layer


def make_banner(path: Path, w: int = 328, h: int = 628):
    img = Image.new("RGB", (w, h), BG)
    img = Image.alpha_composite(img.convert("RGBA"), radial_glow(w, h, w * 0.5, h * 0.30, w * 0.75, GREEN, 26))
    d = ImageDraw.Draw(img)

    # pumpkin logo with a soft green under-glow
    logo = Image.open(LOGO).convert("RGBA")
    lw = int(w * 0.56)
    lh = int(lw * logo.height / logo.width)
    logo = logo.resize((lw, lh), Image.LANCZOS)
    lx, ly = (w - lw) // 2, int(h * 0.24) - lh // 2
    img = Image.alpha_composite(img, radial_glow(w, h, w * 0.5, ly + lh * 0.5, lw * 0.75, GREEN, 60))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, w - 1, h - 1], radius=10, outline=BORDER, width=2)
    img.paste(logo, (lx, ly), logo)

    def spaced(y, text, font, fill, extra=0, align_w=None):
        """Draw text with letter spacing (extra px per char), centered."""
        widths = [d.textlength(ch, font=font) + extra for ch in text]
        total = sum(widths) - (extra if text else 0)
        x = ((align_w or w) - total) / 2
        for ch, cw in zip(text, widths):
            d.text((x, y), ch, font=font, fill=fill)
            x += cw

    name_y = int(h * 0.60)
    f_name = ImageFont.truetype(str(XB), int(w * 0.105))
    spaced(name_y, "CZ-UPSCALER", f_name, GREEN, extra=1)
    f_sub = ImageFont.truetype(str(BD), int(w * 0.052))
    spaced(name_y + int(w * 0.155), "PRINT STUDIO", f_sub, PURPLE, extra=int(w * 0.030))

    d = ImageDraw.Draw(img)
    f_ver = ImageFont.truetype(str(BD), int(w * 0.045))
    ver = "เวอร์ชัน 1.0.0"
    vw = d.textlength(ver, font=f_ver)
    d.text(((w - vw) / 2, h - int(w * 0.16)), ver, font=f_ver, fill=MUTED)

    img.convert("RGB").save(path, "BMP")
    print("wrote", path, img.size)


def make_small(path: Path, w: int = 110, h: int = 116):
    # pure-white background: blends into the wizard page chrome (no dark box)
    img = Image.new("RGB", (w, h), (255, 255, 255))
    logo = Image.open(LOGO).convert("RGBA")
    lw = int(w * 0.92)
    lh = int(lw * logo.height / logo.width)
    logo = logo.resize((lw, lh), Image.LANCZOS)
    img.paste(logo, ((w - lw) // 2, (h - lh) // 2), logo)
    img.convert("RGB").save(path, "BMP")
    print("wrote", path, img.size)


if __name__ == "__main__":
    make_banner(OUT / "wizard_banner.bmp")
    make_small(OUT / "wizard_small.bmp")
