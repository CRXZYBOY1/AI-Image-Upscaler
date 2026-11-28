# คู่มือออกเวอร์ชันใหม่ + Auto-Update (สำหรับผู้พัฒนา)

Repo ที่ใช้: **https://github.com/CRXZYBOY1/AI-Image-Upscaler** (ต้องตั้งเป็น Public เสมอ)

ระบบอัปเดตในตัวโปรแกรม: ลูกค้าเปิดโปรแกรม → โปรแกรมไปอ่าน `update.json` จาก repo → ถ้ามีเวอร์ชันใหม่จะแจ้ง → ลูกค้ากดปุ่มเดียว ดาวน์โหลด-ติดตั้ง-เปิดใหม่ จบในตัว

## ลูกค้าต้องทำอะไร? → ไม่ต้องทำอะไรเลย

1. เปิดโปรแกรม (เช็คเวอร์ชันใหม่เองใน ~3 วินาที — เน็ตมีปัญหาก็ข้ามไปเงียบๆ)
2. มีเวอร์ชันใหม่ → หน้าต่างแจ้งพร้อมโน้ต → กด **"ดาวน์โหลดและติดตั้ง"**
3. ดาวน์โหลด (มี progress + ตรวจ sha256) → ปิดตัวเอง → ติดตั้งแบบเงียบ → **เปิดใหม่ให้เอง**
   (ไม่ต้องใช้แอดมิน, ค่า settings ไม่หาย)

## ครั้งแรกครั้งเดียว: ตั้ง repo ให้พร้อม (ทำบนเว็บ ลากวางอย่างเดียว ไม่ต้องใช้คำสั่ง)

1. **เปลี่ยนเป็น Public**: หน้า repo → Settings → เลื่อนลงสุด "Danger Zone" → Change visibility → Change to **Public** → ยืนยัน
2. **อัปโหลด update.json** (สร้างจากขั้นตอนด้านล่าง): หน้า repo → ปุ่ม **Add file → Upload files** → ลากไฟล์ `update.json` → Commit changes
3. **สร้าง Release ใส่ตัวติดตั้ง**: หน้า repo → **Releases → Create a new release** → ใส่ tag `v1.0.0` → ลากไฟล์ `CZ-UPSCALER-Setup-1.0.0.exe` ลงช่องแนบ → Publish

เช็คว่าใช้ได้: เปิด `https://raw.githubusercontent.com/CRXZYBOY1/AI-Image-Upscaler/main/update.json` ในเบราว์เซอร์ → ต้องเห็น JSON (ถ้า 404 = ยังเป็น Private หรือไฟล์ยังไม่ได้อัป)

## ทุกครั้งที่ออกเวอร์ชันใหม่ (4 ขั้น)

1. **แก้เลขเวอร์ชัน 2 จุด**
   - `app/core/constants.py` → `APP_VERSION = "1.1.0"`
   - `build/CZ-UPSCALER.iss` → `#define MyAppVersion "1.1.0"`

2. **บิลด์ครั้งเดียวจบ**
   ```
   build\make_release.bat
   ```
   ได้ `build\release\CZ-UPSCALER-Setup-1.1.0.exe`

3. **อัป GitHub 2 ที่**
   - Releases → Draft a new release → tag `v1.1.0` → ลากตัวติดตั้ง → Publish
   - สร้าง update.json ใหม่ด้วยคำสั่ง (ดึงเวอร์ชัน+sha256 ให้อัตโนมัติ):
     ```powershell
     powershell -File tools\make_update_json.ps1 -NotesTh "สิ่งที่อัปเดต เขียนสั้นๆ ให้ลูกค้าอ่านรู้เรื่อง" -OutFile build\update.json
     ```
     แก้ฟิลด์ `url` ในไฟล์ที่ได้เป็นลิงก์ release ของเวอร์ชันนั้น:
     `https://github.com/CRXZYBOY1/AI-Image-Upscaler/releases/download/v1.1.0/CZ-UPSCALER-Setup-1.1.0.exe`
   - Add file → Upload files → ทับ update.json เดิม → Commit
   - (ขั้นตอนนี้ **ผลักเว็บ cz-tools.xyz ขึ้นอัตโนมัติ** ให้แล้ว — สคริปต์ sync เว็บจาก `Web-Main\` ไป repo `cztools-main` แล้ว Coolify จะ redeploy เอง ถ้าไม่อยาก sync เว็บใส่ `-SkipSync`)

4. **เสร็จ** — ลูกค้าทุกเครื่องที่เปิดโปรแกรมหลังจากนี้จะเห็นแจ้งเวอร์ชันใหม่ทันที

## Sync เว็บ cz-tools.xyz (ทำอัตโนมัติแล้ว)

- เว็บหลักอยู่ที่โฟลเดอร์ `Web-Main\` และ deploy จาก repo **https://github.com/CRXZYBOY1/cztools-main** (Coolify)
- รัน `make_update_json.ps1` ทุกครั้ง = เว็บถูกผลักขึ้นด้วย (ถ้าเว็บไม่มีอะไรเปลี่ยนจะข้ามเอง)
- เรียก sync อย่างเดียวได้:
  ```powershell
  powershell -File tools\sync_web_to_cztools.ps1
  ```
- clone ที่ใช้ sync เก็บที่ `%USERPROFILE%\.cztools-sync\cztools-main` — ลบทิ้งได้ สคริปต์ clone ใหม่ให้เอง

## กฎที่ต้องจำ

- `version` ใน update.json ต้อง **มากกว่า** เวอร์ชันที่ลูกค้ามี ถึงจะแจ้ง (1.0.0 < 1.0.1 < 1.1.0 < 2.0)
- **ห้ามทำ repo เป็น Private** — ลิงก์ raw/release จะต้องล็อกอิน ระบบอัปเดตจะพังทันที
- ใน repo นี้ไม่ต้องใส่โค้ดโปรแกรม — มีแค่ `update.json` + ตัวติดตั้งใน Releases ก็พอ
- sha256 ต้องตรงกับไฟล์ที่อัปจริง (สคริปต์คำนวณให้อัตโนมัติแล้ว อย่าแก้มือ)
- GitHub แคชไฟล์ raw ~5 นาที — หลังอัป update.json ลูกค้าอาจเห็นแจ้งช้าสุด ~5 นาที เป็นเรื่องปกติ
- อัปเดตทับไฟล์ update.json ผ่านเว็บ (แก้ไฟล์แล้ว Commit) ใช้ได้เลย ไม่ต้องสนใจ sha ของไฟล์เก่า

## ทดสอบก่อนแจกจริง (แนะนำ)

1. สร้าง update.json ชั่วคราวที่ใส่ `"version": "9.9.9"` + url ชี้ตัวติดตั้งจริง → อัปขึ้น repo
2. เปิดโปรแกรม / กด "ตรวจสอบเดี๋ยวนี้" → ต้องขึ้นแจ้ง v9.9.9 → กดดาวน์โหลด → ติดตั้งจบ → เปิดใหม่ได้
3. แก้ update.json กลับเป็นเวอร์ชันจริง
