"""Thai / English UI strings. Usage: t("key") or t("key", count=2)."""
from __future__ import annotations

STRINGS: dict[str, tuple[str, str]] = {
    # (th, en)
    "app_title": ("CZ-UPSCALER — สตูดิโอพิมพ์มืออาชีพ", "CZ-UPSCALER — Professional Print Studio"),
    # Nav
    "nav_dashboard": ("แดชบอร์ด", "Dashboard"),
    "nav_upscaler": ("ขยายภาพ AI", "  AI Upscaler"),
    "nav_enhance": ("ปรับแต่งภาพ", "  Image Enhancement"),
    "nav_print_size": ("ขนาดงานพิมพ์", "  Print Size"),
    "nav_color": ("จัดการสี", "  Color Management"),
    "nav_batch": ("ประมวลผลเป็นชุด", "Batch Processing"),
    "nav_export": ("ส่งออกไฟล์", "  Export Center"),
    "nav_models": ("จัดการโมเดล", "  Model Manager"),
    "nav_settings": ("ตั้งค่า", "  Settings"),
    "enhance_hint": (
        "กด ปรับอัตโนมัติ เพื่อจูนความคมชัดจากเนื้อภาพจริง หรือกด รีเซ็ต เพื่อกลับไปที่ผลลัพธ์หลังขยาย",
        "Press Auto Enhance to tune sharpness from the image itself, or Reset to go back to the upscaled result",
    ),
    "nav_more": ("เครื่องมือเพิ่มเติม", "More tools"),
    "nav_less": ("ย่อเมนู", "Fewer menus"),
    # Workspace
    "drop_hint": ("ลากไฟล์ภาพมาวางที่นี่", "Drag & drop an image here"),
    "drop_sub": ("PNG, JPG, TIFF, WEBP, BMP", "PNG, JPG, TIFF, WEBP, BMP"),
    "open_image": ("เปิดภาพ", "Open Image"),
    "original": ("ต้นฉบับ", "Original"),
    "enhanced": ("หลังปรับปรุง", "Enhanced"),
    "split_view": ("เปรียบเทียบ", "Split Compare"),
    "side_by_side": ("วางคู่กัน", "Side by Side"),
    "zoom_100": ("100%", "100%"),
    "zoom_200": ("200%", "200%"),
    "zoom_400": ("400%", "400%"),
    "fit_screen": ("พอดีหน้าจอ", "Fit"),
    "fit_short": ("พอดี", "Fit"),
    "print_preview": ("ตัวอย่างขนาดพิมพ์", "Print Size Preview"),
    # Controls
    "model": ("โมเดล AI", "AI Model"),
    "auto": ("อัตโนมัติ", "Auto"),
    "upscale_factor": ("อัตราขยาย", "Upscale Factor"),
    "processing_mode": ("โหมดประมวลผล", "Processing Mode"),
    "mode_max_quality": ("คุณภาพสูงสุด", "Maximum Quality"),
    "mode_balanced": ("สมดุล", "Balanced"),
    "mode_fidelity": ("คงต้นฉบับ", "Original Fidelity"),
    "mode_print": ("งานพิมพ์", "Print Production"),
    "mode_text_logo": ("ข้อความ & โลโก้", "Text & Logo"),
    "mode_portrait": ("ภาพบุคคล", "Portrait Safe"),
    "ai_strength": ("พลัง AI", "AI Strength"),
    "face_protection": ("ปกป้องใบหน้า", "Face Protection"),
    "face_enhance": ("ปรับใบหน้า", "Face Enhancement"),
    "identity_protection": ("รักษาอัตลักษณ์", "Identity Protection"),
    "text_protection": ("ปกป้องข้อความ", "Text Protection"),
    "sharpen": ("ความคมชัด", "Sharpen"),
    "denoise": ("ลดโนส", "Denoise"),
    "deblur": ("ลดเบลอ", "Deblur"),
    "jpeg_fix": ("ลด artifact JPEG", "JPEG Artifact Removal"),
    "texture_preserve": ("รักษาเนื้อภาพ", "Texture Preservation"),
    "edge_enhance": ("เพิ่มเส้นขอบ", "Edge Enhancement"),
    "anti_alias": ("ลดเหวรอยขอบ", "Anti-Aliasing"),
    "halo_suppress": ("ลด Halo", "Halo Suppression"),
    "banding_reduce": ("ลดลายห่วง", "Banding Reduction"),
    "chroma_denoise": ("ลดโนสสี", "Chroma Noise Reduction"),
    "skin_protect": ("ปกป้องผิว", "Natural Skin Protection"),
    "auto_enhance": ("ปรับอัตโนมัติ", "Auto Enhance"),
    "start": ("เริ่มขยายภาพ", "Start Upscale"),
    "cancel": ("ยกเลิก", "Cancel"),
    "processing": ("กำลังประมวลผล…", "Processing…"),
    "tile_progress": ("ไทล์ {done}/{total} — {pct}%", "tiles {done}/{total} — {pct}%"),
    "job_running": (" AI กำลังขยายภาพ…", " AI upscaling…"),
    # Presets / simple mode
    "presets": ("เลือกแบบเร็ว", "Quick presets"),
    "quick_sign": ("ป้าย / ไวนิล", "Vinyl Sign"),
    "quick_sign_max": ("ไวนิล Max", "Vinyl Max"),
    "quick_portrait": ("ภาพบุคคล", "Portrait"),
    "quick_photo": ("ภาพถ่าย", "Photo"),
    "quick_print": ("พิมพ์คุณภาพสูง", "High-quality print"),
    "quick_anime": ("เกม / อนิเมะ", "Game / Anime"),
    "quick_sticker": ("สติ๊กเกอร์ / โลโก้", "Sticker / Logo"),
    # Reference-style panel
    "panel_title": ("ตั้งค่าการประมวลผล", "Processing Settings"),
    "use_ai": ("ใช้โมเดล AI", "Use AI model"),
    "use_ai_desc": (
        "ปิด = ขยายแบบไม่ใช้ AI (คงต้นฉบับที่สุด)",
        "Off = non-generative resize (most faithful)",
    ),
    "engine": ("AI Engine", "AI Engine"),
    "engine_auto": ("อัตโนมัติ", "Auto"),
    "engine_cuda": ("CUDA GPU (เร็วที่สุด)", "CUDA GPU (fastest)"),
    "engine_cpu": ("CPU (เสถียรที่สุด)", "CPU (most stable)"),
    "save_mode": ("โหมดประหยัดแรม", "Memory Save Mode"),
    "save_mode_desc": (
        "จำกัดการขยายที่ 3x และ Tile 256 px กันเครื่องล้นกับภาพขนาดใหญ่มาก",
        "Caps upscaling at 3x and tiles at 256 px for very large images",
    ),
    "compare_after": ("เปรียบเทียบก่อน-หลัง", "Before / After compare"),
    "compare_after_desc": (
        "ขยายเสร็จแล้วเปิด split view ให้เอง",
        "Opens split view automatically when done",
    ),
    "scale": ("ขนาดภาพ", "Scale"),
    "scale_auto": ("ออโต้", "Auto"),
    "noise": ("ลดสัญญาณรบกวน (Noise)", "Noise Reduction"),
    "noise_none": ("ไม่", "None"),
    "noise_light": ("เบา", "Light"),
    "noise_medium": ("กลาง", "Medium"),
    "noise_heavy": ("มาก", "Heavy"),
    "noise_max": ("สุด", "Max"),
    "tta": ("TTA Ensemble", "TTA Ensemble"),
    "tta_hint": (
        "วิเคราะห์ภาพหลายมุมแล้วรวมผลลัพธ์เข้าด้วยกัน — คมขึ้นเล็กน้อยแต่ช้าขึ้นตามจำนวน",
        "Analyses several flipped copies and merges them — slightly sharper, slower",
    ),
    "tta_fast": ("0 (เร็ว)", "0 (fast)"),
    "tta_quality": ("4 (คุณภาพ)", "4 (quality)"),
    "alpha": ("Alpha Channel", "Alpha Channel"),
    "alpha_auto": ("อัตโนมัติ", "Auto"),
    "alpha_force": ("บังคับเก็บ", "Force"),
    "detail_adj": ("ปรับแต่งละเอียด", "Advanced"),
    "pd_photo": ("รายละเอียดธรรมชาติ ใช้โมเดลคมที่สุด", "Natural detail, sharpest model"),
    "pd_portrait": ("คมชัดใบหน้า", "Sharp faces"),
    "pd_product": ("โฆษณา / สินค้า", "Ads / products"),
    "pd_sign": ("ตัวอักษรคมชัด งานพิมพ์ไม่แตก", "Crisp text, print-safe"),
    "pd_sign_max": (
        "ความคมสูงสุดด้วยโมเดล SwinIR — ต้องโหลดโมเดลก่อน (136 MB) งานป้ายที่ต้องคมจัด",
        "Maximum sharpness via the SwinIR model — needs a 136 MB download, for the most demanding sign work",
    ),
    "pd_anime": ("กราฟิกสีสันจัด", "Vivid graphics"),
    "pd_sticker": ("เส้นขอบคมเต็มที่ งานไม่แตก", "Hard edges, print-safe"),
    "mode_auto": ("อัตโนมัติ (แนะนำ)", "Auto (recommended)"),
    "model_auto": ("อัตโนมัติ — ให้โปรแกรมเลือกให้ตามงาน", "Auto — the app picks per job type"),
    "factor_auto": ("อัตโนมัติ (แนะนำ)", "Auto (recommended)"),
    "advanced": ("ปรับแต่งขั้นสูง", "Advanced settings"),
    "face_suggested": (
        "พบใบหน้าในภาพ — แนะนำให้เปิดปกป้องใบหน้า",
        "Face detected — consider turning on Face Protection.",
    ),
    "preset_applied": ("ใช้พรีเซ็ตแล้ว", "Preset applied"),
    "simple_note": (
        "เลือกพรีเซ็ตเดียวแล้วกดเริ่มได้เลย ไม่ต้องปรับอะไรเพิ่ม",
        "Pick a preset and press Start — nothing else to set.",
    ),
    # Print
    "print_target": ("ขนาดชิ้นงานจริงตอนพิมพ์", "Actual print size"),
    "width": ("ความกว้าง", "Width"),
    "height": ("ความสูง", "Height"),
    "unit": ("หน่วย", "Unit"),
    "dpi": ("DPI/PPI", "DPI/PPI"),
    "pixel_dimensions": ("ขนาดพิกเซล", "Pixel Dimensions"),
    "print_resolution": ("ความละเอียดพิมพ์", "Print Resolution"),
    "aspect_lock": ("ล็อกสัดส่วน", "Aspect Ratio Lock"),
    "fit": ("พอดี", "Fit"),
    "fill": ("เต็มกรอบ", "Fill"),
    "crop": ("ครอบตัด", "Crop"),
    "stretch": ("ยืด", "Stretch"),
    "bleed": ("ขอบรั่ว", "Bleed"),
    "safe_margin": ("ระยะปลอดภัย", "Safe Margin"),
    "effective_ppi": ("PPI ที่ได้จริง", "Effective PPI"),
    "upscale_ratio": ("อัตราขยาย", "Upscale ratio"),
    "model_not_installed": (
        "ยังไม่ได้ติดตั้งโมเดลนี้ — ดาวน์โหลดได้ในหน้า จัดการโมเดล",
        "Model not installed — download it in Model Manager",
    ),
    "preset_model_missing": (
        "โหมดนี้ใช้โมเดลเฉพาะที่ยังไม่ได้โหลด — เปิดหน้า 'จัดการโมเดล' เพื่อดาวน์โหลดก่อน แล้วงานจะคมเต็มที่",
        "This mode needs a model that is not downloaded yet — open Model Manager and download it first",
    ),
    "needs_from_source": ("ต้องขยาย {x} เท่าจากต้นฉบับ", "needs {x}x from source"),
    "low_res_hint": (
        "ต้นฉบับต้องขยาย {x} เท่า — เช็คคุณภาพที่ 100% ก่อนพิมพ์",
        "source needs {x}x upscale — check quality at 100%",
    ),
    "aspect_ratio": ("สัดส่วนภาพ", "Aspect Ratio"),
    # Color
    "rgb": ("RGB", "RGB"),
    "cmyk": ("CMYK", "CMYK"),
    "color_mode": ("โหมดสี", "Color Mode"),
    "source_profile": ("โปรไฟล์ต้นทาง", "Source Profile"),
    "target_profile": ("โปรไฟล์ปลายทาง", "Target Profile"),
    "icc_import": ("นำเข้าโปรไฟล์ ICC…", "  Import ICC profile…"),
    "icc_import_ok": ("นำเข้าโปรไฟล์แล้ว: {name}", "Profile imported: {name}"),
    "icc_import_failed": ("นำเข้าโปรไฟล์ไม่สำเร็จ", "Could not import the profile"),
    "rendering_intent": ("วิธีการแปลงสี", "Rendering Intent"),
    "intent_perceptual": ("การรับรู้", "Perceptual"),
    "intent_relative": ("สัมพันธ์สี", "Relative Colorimetric"),
    "intent_saturation": ("ความจัด", "Saturation"),
    "intent_absolute": ("สัมพันธ์สัมบูรณ์", "Absolute Colorimetric"),
    "bpc": ("ชดเชยจุดดำ", "Black Point Compensation"),
    "soft_proof": ("ตรวจตัวอย่าง CMYK", "CMYK Soft Proof"),
    "gamut_warning": ("เตือนสีนอกขอบเขต", "Out-of-Gamut Warning"),
    "gamut_detail": (
        "ของพิกเซลอยู่นอกขอบเขตสีที่งานพิมพ์รองรับ",
        "of pixels fall outside the printable gamut",
    ),
    "gamut_unavailable": ("ตรวจขอบเขตสีไม่ได้", "gamut check unavailable"),
    "out_of_gamut_ok": ("สีนอกขอบเขต", "out-of-gamut"),
    # Export
    "export": ("ส่งออก", "Export"),
    "format": ("ฟอร์แมต", "Format"),
    "preset": ("พรีเซ็ต", "Preset"),
    "preset_vinyl": ("พิมพ์ไวนิล", "Vinyl Printing"),
    "preset_sticker": ("พิมพ์สติ๊กเกอร์", "Sticker Printing"),
    "preset_banner": ("ป้ายขนาดใหญ่", "Large Format Banner"),
    "preset_photo": ("พิมพ์ภาพถ่าย", "Photo Printing"),
    "preset_archive": ("คลังคุณภาพสูงสุด", "Maximum Quality Archive"),
    "preset_custom": ("กำหนดเอง", "Custom Print Profile"),
    "compression": ("การบีบอัด", "Compression"),
    "bit_depth": ("ความละเอียดบิต", "Bit Depth"),
    "bleed_marks": ("เส้นตัด/ครอป", "Bleed / Crop Marks"),
    "preflight": ("ตรวจก่อนพิมพ์", "Print Preflight"),
    "export_now": ("ส่งออกเลย", "Export Now"),
    # Analyzer
    "quality_analyzer": ("วิเคราะห์คุณภาพ", "Print Quality Analyzer"),
    "verdict_excellent": ("ดีเยี่ยม", "Excellent"),
    "verdict_good": ("ดี", "Good"),
    "verdict_acceptable": ("ใช้ได้", "Acceptable"),
    "verdict_low": ("คุณภาพต่ำ", "Low Quality"),
    "verdict_risk": ("ความเสี่ยงสูง", "High Risk"),
    # Bottom panel
    "gpu_cpu": ("GPU / CPU", "GPU / CPU"),
    "memory": ("หน่วยความจำ", "Memory"),
    "workload": ("งานที่ต้องทำ", "Workload"),
    "status": ("สถานะ", "Status"),
    "warnings": ("คำเตือน", "Warnings"),
    "errors": ("ข้อผิดพลาด", "Errors"),
    # Face / text
    "face_warning": (
        "ต้นฉบับมีรายละเอียดใบหน้าไม่เพียงพอ ไม่สามารถรับประกันรายละเอียดใบหน้าที่ถูกต้องได้",
        "Source has insufficient facial detail; accurate facial detail cannot be guaranteed.",
    ),
    "text_warning": (
        "ตรวจพบบริเวณข้อความที่อาจถูก AI เปลี่ยนแปลง สามารถสลับกลับเป็น Non-Generative Upscaling ได้",
        "Text regions may be altered by AI. You can revert those regions to non-generative upscaling.",
    ),
    "no_icc_warning": (
        "ยังไม่เลือกโปรไฟล์ ICC ปลายทาง สำหรับงานพิมพ์ CMYK ควรเลือกโปรไฟล์ของเครื่องพิมพ์",
        "No target ICC profile selected. For CMYK printing, select your printer's profile.",
    ),
    # Model manager
    "installed_models": ("โมเดลที่ติดตั้ง", "Installed Models"),
    "available_models": ("โมเดลที่ดาวน์โหลดได้", "Available Models"),
    "download": ("ดาวน์โหลด", "Download"),
    "verify": ("ตรวจสอบ", "Verify"),
    "remove": ("ลบ", "Remove"),
    "vram_req": ("VRAM ที่ต้องใช้", "VRAM Requirement"),
    "installed_badge": ("ติดตั้งแล้ว", "Installed"),
    "not_installed_badge": ("ยังไม่ได้โหลด", "Not downloaded"),
    "models_summary": ("ติดตั้งแล้ว {n}/{total} โมเดล — ระบบเลือกให้เองตอนขยาย ไม่ต้องเลือกเอง", "{n}/{total} models installed — the app picks one automatically when upscaling"),
    "downloading": ("กำลังดาวน์โหลด…", "Downloading…"),
    "download_ok": ("ดาวน์โหลดเสร็จ", "Download complete"),
    "verify_ok": ("ตรวจสอบผ่าน", "Verified"),
    "verify_failed": ("ตรวจสอบไม่ผ่าน", "Verification FAILED"),
    "removed": ("ลบแล้ว", "Removed"),
    "credit": ("พัฒนาโดย METHA CHANONTREE", "Developed by METHA CHANONTREE"),
    # what each model is for
    "use_realesr-general-x4v3": ("งานทั่วไปและงานผสมทุกแบบ — ตัวหลักของโปรแกรม ใช้ได้ทุกงาน", "All-round: photos and mixed work — the program's default pick"),
    "use_realesrnet-x4plus": ("ตัวหนังสือ โลโก้ กราฟิกแบน — ซื่อสัตย์กับต้นฉบับที่สุด เหมาะกับงานป้าย", "Text, logos, flat graphics — most faithful to the source; ideal for signs"),
    "use_realesr-animevideov3": ("อนิเมะ เกม ภาพ 2D — เร็วมาก ใช้หน่วยความจำน้อยที่สุด", "Anime, games, 2D art — the fastest and lightest"),
    "use_esrgan-srx4-df2k": ("ภาพถ่าย texture หนัก (โมเดลคอมมูนิตี้) — แต่งเนื้อภาพเยอะ ไม่เหมาะกับตัวหนังสือ", "Community model for heavy-texture photos — not for text"),
    "use_swinir-realsr-x4": (
        "ความชัดระดับสูงสำหรับภาพถ่าย — เก็บรายละเอียดคมกริบแบบ transformer ไฟล์ใหญ่ ใช้เวลานานกว่าตัวหลัก เหมาะกับงานพิมพ์ที่ต้องคมสูงสุด",
        "High-sharpness photo upscaler — transformer-level crisp detail; large file and slower than the default, for the most demanding print work",
    ),
    "use_nomos8k-dat-x4": (
        "คมชัดสูงสุดสำหรับภาพถ่าย/สติกเกอร์ — ขอบคม เก็บ texture ละเอียดมาก รับมือภาพ JPEG คุณภาพต่ำ (ไฟล์ใหญ่ ใช้เวลานาน)",
        "Maximum sharpness for photos and stickers — very crisp edges and texture, handles low-quality JPEG sources; large file and slower",
    ),
    "use_4xnomosuni-span": (
        "โมเดลเบาสำหรับเครื่องที่ไม่ได้การ์ดจอ หรือไฟล์รูปเยอะ — ไฟล์เล็กแค่ 4 MB เร็วมาก และคมกว่าตัวหลัก 2 เท่า เหมาะกับภาพจากมือถือที่ถูกบีบอัด JPEG (ไม่แนะนำกับงานตัวหนังสือ/โลโก้)",
        "Light model for machines without a usable GPU, or big batches — only 4 MB, very fast, twice as sharp as the default; built for JPEG sources from phones (not for text or logos)",
    ),
    "use_nafnet-deblur": (
        "ล้างเบลอภาพถ่าย — ถ่ายมือสั่น/โฟกัสไม่ติด ให้คมกลับมาแบบไม่แตก ใช้กับการขยายไม่เกิน 2 เท่า (โมเดลล้างเบลอ ไม่ใช่ตัวขยาย)",
        "Photo deblur — restores camera-shake / missed-focus shots without artifacts; use at 2x or below (a deblur net, not an upscaler)",
    ),
    "tile_sign": ("ป้ายไวนิล", "Vinyl sign"),
    "tile_sign_desc": (
        "งานป้าย แบนเนอร์ ป้ายผ้าไวนิล โฆษณา",
        "Signs, banners, vinyl and print ads",
    ),
    "tile_sticker": ("สติ๊กเกอร์ / โลโก้", "Sticker / logo"),
    "tile_sticker_desc": ("ตัดพื้นหลัง โลโก้ งานร้านค้า ไวนิล", "Cut-outs, logos, shop work, vinyl"),
    "tile_photo": ("ภาพถ่าย", "Photo"),
    "tile_photo_desc": (
        "ภาพคุณภาพสูง รูปคน รูปสินค้า งานแต่งงาน",
        "High-quality photos — people, products, weddings",
    ),
    "tile_old_photo": ("ภาพเก่า", "Old photo"),
    "tile_old_photo_desc": (
        "ลบรอยขีด คราบ ฝุ่น ฟื้นสีซีด",
        "Scratches, dust, faded colour",
    ),
    "quick_old_photo": ("ภาพเก่า", "Old photo"),
    "pd_old_photo": (
        "ภาพเก่า/ภาพซีด — ฟื้นสีที่ซีดจาง ลบฝุ่นและรอยขีดเบา ฟื้นใบหน้าอัตโนมัติ",
        "Old/faded photos — recovers washed-out colour, removes dust and light scratches, restores faces",
    ),
    # Settings page
    "language": ("ภาษา", "Language"),
    "theme": ("ธีม", "Theme"),
    "device": ("อุปกรณ์ประมวลผล", "Compute Device"),
    "gpu_select": ("เลือก GPU", "GPU Device"),
    "tile_size": ("ขนาด Tile", "Tile Size"),
    "tile_hint": (
        "แบ่งภาพเป็นส่วน ๆ เพื่อประหยัดหน่วยความจำการ์ดจอ — ปล่อยไว้ที่ ออโต้ ดีที่สุด",
        "Splits the image into tiles to fit VRAM — leaving it on Auto is best",
    ),
    "tile_overlap": ("ส่วนทับของ Tile", "Tile Overlap"),
    "batch_size": ("ขนาดชุดงาน", "Batch Size"),
    "threads": ("จำนวนเธรด", "Processing Threads"),
    "memory_opt": ("จัดการหน่วยความจำ", "Memory Optimization"),
    "output_folder": ("โฟลเดอร์ผลลัพธ์", "Default Output Folder"),
    "temp_folder": ("โฟลเดอร์ชั่วคราว", "Temporary Files Folder"),
    "default_dpi": ("DPI เริ่มต้น", "Default DPI"),
    "default_profile": ("โปรไฟล์ ICC เริ่มต้น", "Default ICC Profile"),
    "default_format": ("ฟอร์แมตเริ่มต้น", "Default Export Format"),
    "auto_update": ("ตรวจสอบอัปเดตอัตโนมัติ", "Automatic Update Check"),
    "update_forced": (
        "พบเวอร์ชันใหม่ v{version} — กำลังอัปเดตให้อัตโนมัติ",
        "New version v{version} found — updating automatically",
    ),
    "update_forced_failed": (
        "อัปเดตอัตโนมัติไม่สำเร็จ — ใช้โปรแกรมต่อได้ตามปกติ (จะลองใหม่เมื่อเปิดครั้งหน้า)",
        "Automatic update failed — you can keep working; it retries on the next launch",
    ),
    "auto_update_desc": (
        "เช็คเวอร์ชันใหม่ตอนเปิดโปรแกรม",
        "Check for a new version on startup",
    ),
    "update_check_now": ("ตรวจสอบเดี๋ยวนี้", "Check Now"),
    "update_checking": ("กำลังตรวจสอบอัปเดต…", "Checking for updates…"),
    "update_latest": ("คุณใช้เวอร์ชันล่าสุดแล้ว (v{})", "You are on the latest version (v{})"),
    "update_new_title": ("มีเวอร์ชันใหม่!", "Update Available!"),
    "update_new_text": (
        "CZ-UPSCALER เวอร์ชัน {} พร้อมให้ติดตั้งแล้ว",
        "CZ-UPSCALER {} is ready to install",
    ),
    "update_download": ("ดาวน์โหลดและติดตั้ง", "Download && Install"),
    "update_later": ("ภายหลัง", "Later"),
    "update_failed": ("ตรวจสอบอัปเดตไม่สำเร็จ", "Update check failed"),
    "update_downloading": ("กำลังดาวน์โหลดตัวติดตั้ง…", "Downloading the installer…"),
    "update_launching": ("ดาวน์โหลดเสร็จ — โปรแกรมจะปิดและเริ่มติดตั้งอัตโนมัติ", "Download complete — the app will close and the installer will start"),
    "update_busy": ("มีงานกำลังประมวลผลอยู่ — อัปเดตหลังจบงานก่อนแล้วค่อยกดใหม่", "A job is still processing — update after it finishes, then try again"),
    "update_download_failed": ("ดาวน์โหลดไม่สำเร็จ", "Download failed"),
    "autosave_desc": (
        "เขียนผลลัพธ์ลงโฟลเดอร์บันทึกทันทีที่ขยายเสร็จ กันงานหาย",
        "Write the finished result to the save folder as soon as upscaling completes",
    ),
    "openfolder_desc": (
        "เด้งหน้าต่าง Explorer ชี้ที่ไฟล์ที่เพิ่งเซฟ",
        "Pop Explorer on the freshly saved file",
    ),
    "set_general": ("ทั่วไป", "General"),
    "settings_sub": ("ปรับโปรแกรมให้เข้าร้านของคุณ", "Tune the app for your shop"),
    "set_update": ("อัปเดตโปรแกรม", "Updates"),
    "update_auto_hint": (
        "โปรแกรมจะเช็กและติดตั้งเวอร์ชันใหม่ให้อัตโนมัติทุกครั้งที่เปิดใช้งาน",
        "The app checks for and installs updates automatically on every launch",
    ),
    # tool page headers / cards
    "enhance_sub": (
        "เกลาความคมและนอยส์ของผลลัพธ์หลังขยาย ให้ตัวหนังสือและขอบภาพอ่านง่ายขึ้น",
        "Post-upscale tuning for sharper text and cleaner edges",
    ),
    "enhance_card": ("ปรับปรุงผลลัพธ์", "Result Enhancement"),
    "print_sub": (
        "ตั้งขนาดงานจริงเป็นเซนติเมตร ระบบคำนวณพิกเซลและ DPI ให้เอง",
        "Set the real job size in cm — pixels and DPI are calculated for you",
    ),
    "print_prep": ("การเตรียมพิมพ์", "Print Preparation"),
    "color_sub": (
        "แปลงสีงานพิมพ์ด้วยโปรไฟล์ ICC จริง พร้อมเตือนสีที่พิมพ์ไม่ได้",
        "Profile-based colour conversion with out-of-gamut warnings",
    ),
    "color_card": ("การแปลงสีสำหรับงานพิมพ์", "Colour Conversion"),
    "bpc_desc": (
        "จัดจุดดำระหว่างโปรไฟล์ให้ดำสนิทพอดี ไม่จมหรือจางเกินไป",
        "Matches black levels between profiles so dark tones stay solid",
    ),
    "export_sub": (
        "จ่ายไฟล์ให้โรงพิมพ์: ฟอร์แมต สี และการเตรียมพิมพ์ ครบในไฟล์เดียว",
        "Hand the shop one complete file — format, colour and preparation",
    ),
    "export_card": ("รูปแบบไฟล์", "File Format"),
    "bleed_marks_desc": (
        "เพิ่มเส้นตัด/เส้นประกบสำหรับงานพิมพ์ลงในไฟล์ PDF",
        "Adds crop marks to the PDF for the print shop",
    ),
    "font_scale": ("ขนาดตัวหนังสือ", "Font size"),
    "render_scale": ("ความคมชัดของการแสดงผล", "Render sharpness"),
    "render_scale_desc": (
        "เรนเดอร์ทั้งโปรแกรมที่ความละเอียดสูงขึ้น ทำให้ตัวอักษรคมชัดขึ้นจริง (125% แนะนำสำหรับจอ 2K) — ต้องปิดแล้วเปิดโปรแกรมใหม่จึงจะมีผล",
        "Renders the whole app at a higher pixel density for genuinely sharper text (125% recommended for 2K screens) — takes effect after restarting the app",
    ),
    "restart_required": (
        "บันทึกแล้ว — ปิดแล้วเปิดโปรแกรมใหม่เพื่อให้ความคมชัดมีผล",
        "Saved — restart the app to apply the new render sharpness",
    ),
    "set_performance": ("ประสิทธิภาพ", "Performance"),
    "set_files": ("ไฟล์และการบันทึก", "Files & Saving"),
    "set_print": ("งานพิมพ์เริ่มต้น", "Print Defaults"),
    "save_settings": ("บันทึกการตั้งค่า", "Save Settings"),
    "settings_saved": ("บันทึกการตั้งค่าแล้ว", "Settings saved"),
    "browse": ("เลือก…", "Browse…"),
    "reset": ("คืนค่า", "Reset"),
    # General
    "ok": ("ตกลง", "OK"),
    "warning": ("เตือน", "Warning"),
    "error": ("ข้อผิดพลาด", "Error"),
    "insufficient_pixels": (
        "พิกเซลไม่เพียงพอสำหรับขนาดที่ระบุ ต้องขยายภาพมากกว่าที่ต้นฉบับรองรับ",
        "Insufficient pixels for the target size; upscaling exceeds what the source supports well.",
    ),
    "done": ("เสร็จสิ้น", "Done"),
    "ready": ("พร้อมใช้งาน", "Ready"),
    "cancelled": ("ยกเลิกแล้ว", "Cancelled"),
    "open_folder": ("เปิดโฟลเดอร์", "Open folder"),
    "eta_sec": ("เหลือ ~{s} วิ", "~{s}s left"),
    "eta_min": ("เหลือ ~{m} นาที", "~{m} min left"),
    "export_failed": ("ส่งออกไม่สำเร็จ", "Export failed"),
    "export_ok": ("ส่งออกสำเร็จ", "Export complete"),
    "download_result": ("ดาวน์โหลดผลลัพธ์", "Download result"),
    "dl_png": ("PNG — คุณภาพเต็ม (แนะนำ)", "PNG — full quality (recommended)"),
    "dl_tiff": ("TIFF — ส่งโรงพิมพ์", "TIFF — for print shops"),
    "dl_pdf": ("PDF — งานพิมพ์พร้อมเส้นครอป", "PDF — print with crop marks"),
    "quick_cmyk_not_converted": (
        "บันทึกเป็น RGB แทน — ยังไม่ได้แปลง CMYK (กดปุ่มแปลง CMYK ในหน้าจัดการสี แล้วดาวน์โหลดอีกครั้งจะได้ไฟล์ CMYK)",
        "Saved as RGB instead — CMYK was never converted (press Convert to CMYK in Color Management, then download again)",
    ),
    "quick_cmyk_no_icc": (
        "บันทึกเป็น RGB แทน — ไม่พบโปรไฟล์ ICC ของ CMYK",
        "Saved as RGB instead — no CMYK ICC profile found",
    ),
    "qc_stair_warning": (
        " ตรวจพบขอบแตก/ลายบล็อกที่โมเดลสร้างเพิ่ม — งานนี้เสี่ยงพิมพ์แล้วไม่คม แนะนำกดปุ่มด้านล่างสลับโมเดลปลอดภัยแล้วขยายใหม่",
        " Detected stair-step/block artifacts the model added — the print may come out jaggy. Use the button below to switch to the safe model and re-run",
    ),
    "qc_fix_btn": (
        " สลับโมเดลปลอดภัยแล้วขยายใหม่",
        " Switch to the safe model and re-run",
    ),
    # simple workflow panel
    "add_image": ("＋  เพิ่มรูปภาพ", "＋  Add Image"),
    "nav_group_main": ("งานหลัก", "Workspace"),
    "nav_group_tools": ("เครื่องมือ", "Tools"),
    "nav_group_system": ("ระบบ", "System"),
    "tuning": ("ปรับแต่งผลลัพธ์", "Finishing"),
    "work_mode": ("โหมดงาน", "Work mode"),
    "scale_x": ("ขยายกี่เท่า (x)", "Upscale (x)"),
    "quick_product": ("สินค้า / โฆษณา", "Product / Ads"),
    "keep_alpha": ("คงพื้นหลังโปร่งใส (PNG)", "Keep transparent background (PNG)"),
    "keep_alpha_desc": (
        "เหมาะกับโลโก้/สติ๊กเกอร์ — เก็บชั้นโปร่งใสของ PNG ต้นฉบับไว้ครบถ้วน",
        "For logos/stickers — fully preserves the source PNG transparency",
    ),
    "face_protection_desc": (
        "เปิด = ฟื้นฟูใบหน้าด้วย AI (CodeFormer) ร่วมกับการขยายภาพโดยอัตโนมัติ — ตา ผิว แก้มชัดขึ้นจริง / ปิด = งดใช้ AI กับใบหน้า (หน้าคงต้นฉบับ 100%)",
        "On = faces are restored by AI (CodeFormer) as part of the upscale — eyes and skin genuinely sharper / Off = face untouched by AI (100% original)",
    ),
    "face_dl_title": ("ฟื้นฟูใบหน้าด้วย AI", "AI Face Restoration"),
    "face_dl_body": (
        "ฟีเจอร์นี้ใช้โมเดล CodeFormer (188 MB) — ดาวน์โหลดครั้งแรกครั้งเดียว จากนั้นใช้ได้ตลอดแบบไม่ต้องโหลดซ้ำ\n\nต้องการดาวน์โหลดเลยหรือไม่?",
        "This feature uses the CodeFormer model (188 MB) — downloaded once, then always available offline.\n\nDownload it now?",
    ),
    "face_dl_progress": (
        "กำลังดาวน์โหลดโมเดลฟื้นฟูใบหน้า… (ครั้งแรกเท่านั้น)",
        "Downloading the face restore model… (first time only)",
    ),
    "face_dl_ok": (
        "ดาวน์โหลดโมเดลฟื้นฟูหน้าเสร็จแล้ว — เปิดใช้งานได้เลย",
        "Face restore model downloaded — ready to use",
    ),
    "face_dl_fail": (
        "ดาวน์โหลดไม่สำเร็จ — ลองใหม่อีกครั้งได้ (หากขัดข้องเปิด/ปิดสวิตช์อีกครั้ง)",
        "Download failed — try again (toggle off/on to retry)",
    ),
    "repair_model_title": ("ไฟล์โมเดลเสียหาย", "Damaged model file"),
    "repair_model_body": (
        "ไฟล์โมเดลนี้ตรวจสอบแล้วพบความเสียหาย (อาจเกิดจากการดาวน์โหลดขาดตอน)\n\nต้องการลบและดาวน์โหลดใหม่เลยหรือไม่?",
        "This model file failed its checksum (the download may have been cut short).\n\nDelete it and download a fresh copy?",
    ),
    "repairing_model": ("กำลังซ่อมแซมโมเดล…", "Repairing model…"),
    "recent_files": ("เปิดงานล่าสุด", "Recent files"),
    "nav_history": ("ประวัติงาน", "  History"),
    "history_title": ("ประวัติงาน", "Job History"),
    "history_sub": (
        "งานที่เปิดล่าสุด — คลิกที่การ์ดเพื่อเปิดงานนั้นต่อ",
        "Recently opened jobs — click a card to continue where you left off",
    ),
    "history_empty": (
        "ยังไม่มีประวัติงาน\nเริ่มงานแรกได้จากปุ่ม ＋ เพิ่มรูปภาพ",
        "No jobs yet\nStart your first job with ＋ Add Image",
    ),
    "open_now": ("เปิด", "Open"),
    "clear_image": ("ล้างรูป", "Clear image"),
    "history_preview": ("ตัวอย่างงาน", "Job preview"),
    "load_into_app": ("โหลดเข้าสู่โปรแกรม", "Load into app"),
    "open_external": ("เปิดด้วยโปรแกรมอื่น", "Open in default app"),
    "close": ("ปิด", "Close"),
    "remove_from_history": ("เอาออก", "Remove"),
    "clear_history": ("ล้างทั้งหมด", "Clear all"),
    "clear_history_confirm": (
        "ล้างประวัติทั้งหมด? (ไฟล์ต้นฉบับไม่ถูกลบ)",
        "Clear the whole history? (source files are not deleted)",
    ),
    "file_missing": ("ไฟล์หาย", "File missing"),
    # splash screen
    "splash_loading_ai": ("กำลังโหลด AI engine…", "Loading AI engine…"),
    "splash_ready": ("กำลังเปิดสตูดิโอ…", "Opening the studio…"),
    "tip_scale": (
        "งานป้ายไม่ต้องขยายเกิน 6 เท่า — ที่ระยะมอง 3 เมตร 150 DPI ก็คมพอ",
        "Signs don't need more than 6x — at 3 m viewing distance 150 DPI is sharp",
    ),
    "tip_alpha": (
        "โลโก้/สติ๊กเกอร์ เปิด 'คงพื้นหลังโปร่งใส' ไว้ก่อนส่งพิมพ์",
        "For logos/stickers turn on 'Keep transparent background' before printing",
    ),
    "tip_face": (
        "รูปมีคน? เปิด 'ปกป้องใบหน้า' — ระบบยึดหน้าเดิมไว้ ไม่ให้เพี้ยน",
        "People in the photo? Turn on 'Face protection' — faces stay untouched",
    ),
    "tip_history": (
        "งานเมื่อวานเปิดใหม่ได้จากหน้า ' ประวัติงาน'",
        "Reopen yesterday's job from the ' History' page",
    ),
    "drop_here": ("ปล่อยเพื่อเปิดรูป", "  Drop to open"),
    "cmyk_first": (
        "ยังไม่มีข้อมูล CMYK — แปลงสีก่อนในหน้า 'จัดการสี' แล้วส่งออกอีกครั้ง",
        "No CMYK data yet — convert colours in Color Management first, then export again",
    ),
    "cmyk_needs_tiff": (
        "ไฟล์ PNG เก็บโหมดสี CMYK ไม่ได้ — เปลี่ยนเป็น TIFF ให้อัตโนมัติแล้ว (งานพิมพ์รับ TIFF/CMYK ตรง ๆ)",
        "PNG cannot store CMYK — switched to TIFF automatically (print shops take TIFF/CMYK directly)",
    ),
    "autosaved": ("บันทึกอัตโนมัติแล้ว", "auto-saved"),
    "auto_save": ("บันทึกผลลัพธ์อัตโนมัติ", "Auto-save results"),
    "open_folder_after_save": ("เปิดโฟลเดอร์หลังบันทึก", "Open folder after saving"),
    "thai_error": ("เกิดข้อผิดพลาด", "An error occurred"),
}

_CURRENT = "th"


def set_language(lang: str) -> None:
    global _CURRENT
    _CURRENT = "en" if lang == "en" else "th"


def t(key: str, **kwargs) -> str:
    pair = STRINGS.get(key)
    if pair is None:
        return key
    s = pair[1] if _CURRENT == "en" else pair[0]
    try:
        return s.format(**kwargs) if kwargs else s
    except (KeyError, IndexError):
        return s


def thai_error(err: str) -> str:
    """Best-effort Thai explanation for common failure strings, so shop staff
    can act without reading an English traceback."""
    err_l = str(err or "").lower()
    for needle, msg in [
        ("out of memory", "หน่วยความจำไม่พอ — ลองเปิด โหมดประหยัดแรม ในปรับแต่งขั้นสูง หรือลดขนาดขยาย"),
        ("cuda error", "การ์ดจอขัดข้อง — ลองสลับ AI Engine เป็น CPU ใน ปรับแต่งขั้นสูง"),
        ("no such file", "ไม่พบไฟล์ — ไฟล์อาจถูกย้ายหรือถูกลบไปแล้ว"),
        ("permission", "ไฟล์ถูกล็อกโดยโปรแกรมอื่น — ปิดโปรแกรมที่เปิดไฟล์นี้อยู่แล้วลองใหม่"),
        ("not installed", "ยังไม่ได้ดาวน์โหลดโมเดล — เครื่องมือเพิ่มเติม → จัดการโมเดล"),
        ("empty image", "ไฟล์ภาพว่างเปล่าหรือเสียหาย"),
        ("failed to load model", "โหลดโมเดลไม่สำเร็จ — ไฟล์โมเดลอาจเสียหาย ไปที่ จัดการโมเดล → ตรวจสอบ → ซ่อมแซมได้เลย"),
        ("download failed", "ดาวน์โหลดไม่สำเร็จ — เช็คอินเทอร์เน็ตแล้วลองใหม่"),
        ("colour conversion failed", "แปลงสีไม่สำเร็จ — โปรไฟล์ ICC ที่เลือกอาจไม่รองรับภาพนี้"),
    ]:
        if needle in err_l:
            return msg
    return "เกิดข้อผิดพลาด: " + str(err)


# ---------------------------------------------------------------- status lines
# Engine status/warning lines stay English internally (stable for tests and
# logs); thai_warn() translates them at display time so shop staff always
# read Thai on screen.
_WARN_PATTERNS: list[tuple[str, str]] = [
    (r"auto-selected model: (\S+)", "ระบบเลือกโมเดลอัตโนมัติ: {0}"),
    (
        r"(\S+) not installed — using (\S+) instead \(download it in Model Manager\)",
        "โมเดล {0} ยังไม่ได้ติดตั้ง — ใช้ {1} แทน (ดาวน์โหลดได้ในหน้า จัดการโมเดล)",
    ),
    (
        r"AI disabled — non-generative Lanczos upscale",
        "ปิดใช้ AI — ขยายภาพแบบคงรายละเอียดเดิม (ไม่มีการสร้างรายละเอียดใหม่)",
    ),
    (
        r"GPU load failed \((.*)\); retrying on CPU",
        "เปิดโมเดลบน GPU ไม่สำเร็จ — สลับไปใช้ CPU ให้แล้ว",
    ),
    (
        r"GPU out of memory \((.*)\); retrying on CPU",
        "แรมการ์ดจอไม่พอ — สลับไปใช้ CPU ให้แล้ว (งานนี้จะช้าขึ้น)",
    ),
    (
        r"faces AI-assisted, anchored to the original \((\d+)\)",
        "ใบหน้า {0} จุด — AI ช่วยให้คมขึ้น แต่ยึดหน้าเดิมไว้ ไม่เพี้ยนจากต้นฉบับ",
    ),
    (
        r"faces restored by CodeFormer \((\d+)\)",
        "ฟื้นฟูใบหน้าด้วย CodeFormer {0} จุด — ตา ผิว แก้มชัดขึ้น คงหน้าเดิมไว้",
    ),
    (
        r"face restore failed on one face; kept the AI result there",
        "ฟื้นฟูหน้า 1 จุดไม่สำเร็จ — ใช้ผลจากการขยายภาพปกติแทน",
    ),
    (
        r"face model unavailable \((.*)\); falling back to face protection",
        "เปิดโมเดลฟื้นฟูหน้าไม่สำเร็จ ({0}) — สลับไปโหมดปกป้องหน้าให้แล้ว",
    ),
    (
        r"faces kept 100% original — AI skipped there \((\d+)\)",
        "ใบหน้า {0} จุด — คงต้นฉบับ 100% (AI ไม่แตะบริเวณนี้)",
    ),
    (
        r"source face detail is low; AI-generated facial detail cannot be guaranteed accurate",
        "รายละเอียดหน้าในต้นฉบับต่ำมาก — AI อาจกู้หน้าได้ไม่แม่น แนะนำใช้ภาพที่ชัดกว่านี้",
    ),
    (
        r"text/logo protection restored (\d+) region\(s\) using non-generative upscaling",
        "กู้ความคมข้อความ/โลโก้ {0} จุด แบบไม่ใช้ AI (คงต้นฉบับ)",
    ),
    (
        r"PDF flattened RGBA onto white; PDF does not carry transparency",
        "PDF ไม่รองรับพื้นโปร่งใส — พื้นโปร่งใสถูกรวมเป็นสีขาวแล้ว",
    ),
    (
        r"no ICC profile embedded; CMYK is untagged DeviceCMYK",
        "ไม่ได้ฝังโปรไฟล์ ICC — CMYK ในไฟล์จึงไม่ได้ระบุโปรไฟล์",
    ),
    (
        r"DPI in file \((.+?)\) differs from requested \((.+?)\)",
        "DPI ในไฟล์ ({0}) ต่างจากที่ขอ ({1})",
    ),
    (
        r"print target unreachable at chosen DPI; file kept at (.+) DPI effective",
        "พิกเซลไม่พอถึง DPI ที่เลือก — บันทึกที่ DPI จริง {0} เพื่อให้ขนาดพิมพ์ตรงตามที่กรอกพอดี",
    ),
]


_THAI_COMBINING = "ัิีึืฺุู็่้๊๋์"


def wrap_thai(text: str) -> str:
    """Zero-width spaces after Thai characters so Qt can line-break.

    Thai has no inter-word spaces, and Qt refuses to break anywhere inside
    one — a wrapped QLabel therefore reports the FULL sentence as its minimum
    width and forces panels wider than the window. A ZWSP after each base
    character (never before a combining mark) restores normal wrapping with
    no visible change to the text."""
    out = []
    n = len(text)
    for i, ch in enumerate(text):
        out.append(ch)
        if "฀" <= ch <= "๿":
            nxt = text[i + 1] if i + 1 < n else ""
            if nxt not in _THAI_COMBINING and nxt != "​":
                out.append("​")
    return "".join(out)


def thai_warn(msg: str) -> str:
    """Thai display translation for engine status lines; pass-through otherwise."""
    import re as _re

    if _CURRENT != "th" or not msg:
        return msg
    for pat, tmpl in _WARN_PATTERNS:
        m = _re.fullmatch(pat, msg.strip())
        if m:
            return tmpl.format(*m.groups())
    return msg


# Preflight check item names (translated at display time)
PF_NAMES: dict[str, str] = {
    "pixel dimensions": "ขนาดพิกเซล",
    "effective PPI": "PPI ที่ใช้จริง",
    "upscale ratio": "อัตราขยาย",
    "text integrity": "ความถูกต้องของตัวอักษร",
    "face integrity": "ความถูกต้องของใบหน้า",
    "colour mode": "โหมดสี",
    "CMYK ICC profile": "โปรไฟล์ ICC (CMYK)",
    "ICC profile": "โปรไฟล์ ICC",
    "gamut": "ขอบเขตสี",
}


def thai_pf_name(name: str) -> str:
    if _CURRENT != "th":
        return name
    return PF_NAMES.get(name, name)


# preflight details + analyzer notes (appended to the thai_warn pattern list)
_WARN_PATTERNS += [
    (
        r"(\d+)x(\d+) px, need (\d+)x(\d+) px for ([\d.]+)x([\d.]+) cm @ (\d+) DPI",
        "ภาพ {0}×{1} px — ต้องการ {2}×{3} px สำหรับงาน {4}×{5} ซม. @ {6} DPI",
    ),
    (
        r"(\d+) PPI \(recommended 150\+ for large format, 300\+ for close viewing\)",
        "{0} PPI (แนะนำ 150+ สำหรับป้ายใหญ่, 300+ สำหรับงานดูใกล้)",
    ),
    (r"([\d.]+)x from source", "ขยายจากต้นฉบับ {0} เท่า"),
    ("possible letterform change", "ตัวอักษรอาจเปลี่ยนรูป — เช็คก่อนส่งพิมพ์"),
    ("facial features may have shifted", "ใบหน้าอาจเพี้ยน — เทียบก่อน-หลังที่ขนาด 100%"),
    (r"output mode: (\S+)", "โหมดสีที่ส่งออก: {0}"),
    ("none selected", "ยังไม่ได้เลือก"),
    ("none embedded", "ไม่ได้ฝังโปรไฟล์"),
    ("colours outside target profile gamut", "มีสีอยู่นอกขอบเขตของโปรไฟล์ปลายทาง"),
    (
        "effective PPI below 100; print will look soft or pixelated",
        "PPI ต่ำกว่า 100 — งานพิมพ์จะไม่คมหรือแตกเป็นตาราง",
    ),
    (
        "significant out-of-gamut colours for the target profile",
        "มีสีจำนวนมากอยู่นอกขอบเขตของโปรไฟล์ปลายทาง",
    ),
    (
        "upscale ratio above 8x; AI-invented detail dominates",
        "ขยายเกิน 8 เท่า — รายละเอียดส่วนใหญ่เป็นการเดาของ AI",
    ),
    (
        "text regions changed noticeably; check letterforms before printing",
        "บริเวณตัวอักษรเปลี่ยนชัดเจน — เช็คตัวอักษรก่อนส่งพิมพ์",
    ),
    (
        "facial features shifted; compare before/after at 100%",
        "ใบหน้าเพี้ยน — เทียบก่อน-หลังที่ขนาด 100%",
    ),
    (
        "no target ICC profile; colour cannot be trusted for CMYK",
        "ไม่มีโปรไฟล์ ICC ปลายทาง — สี CMYK ยังไม่น่าเชื่อถือ",
    ),
    (
        r"plain resize fallback on (\d+)/(\d+) tiles — "
        r"the model failed there \(try a smaller tile size\)",
        "มี {0} จาก {1} ไทล์ที่ AI ทำงานไม่ได้ ระบบจึงขยายแบบธรรมดาแทน — ลองลดขนาดไทล์ในหน้าตั้งค่าขั้นสูง",
    ),
    (
        r"fp16 -> fp32 retry \(NaN guard\)",
        "การ์ดจอคำนวณแบบครึ่งความละเอียดไม่ไหว ระบบสลับเป็นโหมดปลอดภัยให้อัตโนมัติแล้ว",
    ),
]
