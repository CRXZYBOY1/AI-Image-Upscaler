# Generate update.json for the auto-update manifest.
# Usage:  powershell -File tools\make_update_json.ps1 -NotesTh "ข้อความสำหรับลูกค้า"
#         (reads the built installer, fills version + sha256, prints/saves the JSON)
param(
    [string]$NotesTh = "",
    [string]$NotesEn = "",
    [string]$OutFile = "",
    [switch]$SkipSync
)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$iss = Get-Content (Join-Path $root "build\CZ-UPSCALER.iss") -Encoding UTF8
$ver = ([regex]::Match(($iss -join "`n"), 'MyAppVersion\s+"([^"]+)"')).Groups[1].Value
$exe = Join-Path $root "build\release\CZ-UPSCALER-Setup-$ver.exe"
if (-not (Test-Path $exe)) { Write-Error "installer not found: $exe (run build\make_release.bat first)" }
$h = (Get-FileHash $exe -Algorithm SHA256).Hash.ToLower()
$json = [ordered]@{
    version  = $ver
    url      = "ใส่-ลิงก์-ดาวน์โหลดจริง/CZ-UPSCALER-Setup-$ver.exe"
    notes_th = $NotesTh
    notes_en = $NotesEn
    sha256   = $h
}
$out = $json | ConvertTo-Json
if ($OutFile) { $out | Out-File -FilePath $OutFile -Encoding utf8; Write-Output "wrote $OutFile" }
else { Write-Output $out }
Write-Output "แนบตัวติดตั้งขึ้นโฮสต์แล้วแก้ฟิลด์ url เป็นลิงก์จริง"

# ---------- auto: ผลักเว็บ Web-Main ขึ้น cztools-main (Coolify จะ redeploy ให้เอง) ----------
$sync = Join-Path (Split-Path -Parent $MyInvocation.MyCommand.Path) "sync_web_to_cztools.ps1"
if (-not $SkipSync -and (Test-Path (Join-Path $root "Web-Main"))) {
    try { & $sync -Version $ver } catch { Write-Warning "sync cztools-main ไม่สำเร็จ (update.json ออกแล้ว): $_" }
}
