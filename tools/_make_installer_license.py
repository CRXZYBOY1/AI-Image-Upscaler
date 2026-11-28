"""Build license.rtf (Thai, bold & readable) and NOTICES.txt for the installer.

License page redesign: Leelawadee UI (clean Thai UI font), big bold green
section headings, comfortable spacing.
"""
from __future__ import annotations

from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "build" / "installer"
OUT.mkdir(exist_ok=True)


def esc(text: str) -> str:
    out = []
    for ch in text:
        if ch in "\\{}":
            out.append("\\" + ch)
        elif ord(ch) > 127:
            cp = ord(ch)
            if cp > 0xFFFF:
                cp -= 0x10000
                hi, lo = 0xD800 + (cp >> 10), 0xDC00 + (cp & 0x3FF)
                out.append(f"\\u{hi}?\\u{lo}?")
            else:
                s = cp if cp < 0x8000 else cp - 0x10000
                out.append(f"\\u{s}?")
        else:
            out.append(ch)
    return "".join(out)


# f0 = Leelawadee UI (Thai UI font, bold-friendly), f1 = Segoe UI (latin)
HEAD = r"{\fonttbl{\f0\fswiss Leelawadee UI;}{\f1\fswiss Segoe UI;}}\f0"
INK = (25, 28, 26)
GREEN = (27, 94, 32)     # deep readable green (print-safe)
MUTED = (96, 105, 99)


def p(text: str, size: int = 21, bold: bool = False, color=INK, sa: int = 110, keep: bool = False) -> str:
    flags = ("\\sb60" if keep else "") + f"\\sa{sa}"
    b = "\\b " if bold else ""
    bb = "\\b0 " if bold else ""
    r, g, bl = color
    return f"\\pard\\sl276\\slmult1\\{flags[1:]}\\f0\\fs{size}\\cf\\red{r}\\green{g}\\blue{bl} {b}{esc(text)}{bb}\\par\n"


lines = [r"{\rtf1\ansi\deff0", HEAD, r"\fs21\cf\red25\green28\blue26 \par\n"]

lines.append(p("ข้อตกลงการใช้งาน", 30, True, GREEN, sa=30))
lines.append(p("CZ-UPSCALER v1.0.0 · © 2026 CZPrint / METHA CHANONTREE", 19, False, MUTED, sa=210))

lines.append(p("1. สิทธิ์การใช้งานโปรแกรม", 24, True, GREEN, sa=70, keep=True))
lines.append(p("ใช้งานเชิงพาณิชย์ได้ ไม่จำกัดจำนวนเครื่องในธุรกิจของคุณ", 21, True, INK, sa=50))
lines.append(p("ห้ามจำหน่ายโปรแกรมต่อเป็นการค้า", 21, False, INK, sa=50))
lines.append(p("โปรแกรมจัดส่ง \"ตามสภาพ\" — ผู้พัฒนาไม่รับผิดชอบความเสียหายจากการใช้งาน", 21, False, INK, sa=190))

lines.append(p("2. โมเดล AI ที่มาพร้อมเครื่อง (ใช้เชิงพาณิชย์ได้)", 24, True, GREEN, sa=70, keep=True))
lines.append(p("Real-ESRGAN family — BSD-3-Clause © xinntao", 21, False, INK, sa=40))
lines.append(p("SwinIR-L x4 — Apache 2.0 © JingyunLiang", 21, False, INK, sa=40))
lines.append(p("4xNomosUni SPAN x4 — CC-BY-4.0 © Philip Hofmann", 21, False, INK, sa=40))
lines.append(p("4xNomos8kDAT — CC-BY-4.0 © Helaman", 21, False, INK, sa=40))
lines.append(p("รายละเอียดเต็มอยู่ในโฟลเดอร์ติดตั้ง → licenses\\NOTICES.txt", 21, False, MUTED, sa=190))

lines.append(p("3. ซอฟต์แวร์โอเพนซอร์ส", 24, True, GREEN, sa=70, keep=True))
lines.append(p("Qt/PySide6 (LGPL v3) · PyTorch (BSD) · OpenCV (Apache-2.0) · Pillow (MIT-CMU) · tifffile (BSD-2) · pikepdf (MPL-2.0) · spandrel (MIT)", 21, False, INK, sa=60))
lines.append(p("ขอสำเนาซอร์สโค้ดตามข้อกำหนด LGPL ได้ที่ผู้พัฒนาโปรแกรม", 21, False, INK, sa=190))

lines.append(p("ติดตั้งหรือใช้งาน = ยอมรับข้อตกลงนี้ทั้งหมด", 23, True, GREEN, sa=0))

doc = "".join(lines) + "}"
(OUT / "license.rtf").write_text(doc, encoding="ascii")
print("wrote", OUT / "license.rtf", len(doc), "bytes")
