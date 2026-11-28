<#
  Sync เว็บทั้ง 2 ตัวขึ้น GitHub อัตโนมัติ (ใช้ทุกครั้งที่แอปออกเวอร์ชันใหม่)

  ทำอะไร:
    1. อ่านเลขเวอร์ชันจาก build\CZ-UPSCALER.iss
    2. Web-Main\  -> repo cztools-main        (เว็บหลัก cz-tools.xyz)
       WEB\      -> repo czupcaler-web         (เว็บ /upscaler) — อัปเดตเลขเวอร์ชันให้เองก่อน sync
    3. commit + push เฉพาะ repo ที่มีไฟล์เปลี่ยน (ไม่มีเปลี่ยน = ข้าม)
    * Coolify ยังต้องกด Deploy เอง (หรือตั้ง auto-deploy/webhook ใน Coolify)

  Usage:
    powershell -File tools\sync_web_to_cztools.ps1                    # ใช้เวอร์ชันจาก .iss
    powershell -File tools\sync_web_to_cztools.ps1 -Version "1.1.0"   # บังคับเวอร์ชันเอง
#>
param(
    [string]$Version = "",
    [string]$WebMainDir = "",  # ค่าเริ่มต้น: <root>\Web-Main
    [string]$WebAppDir = "",   # ค่าเริ่มต้น: <root>\WEB
    [string]$SyncRoot = ""     # ค่าเริ่มต้น: %USERPROFILE%\.cztools-sync
)
# NOTE: ต้องเป็น Continue — git เขียน stderr ปกติ (progress/fetch) ถ้าเป็น Stop จะกลายเป็น
# NativeCommandError แล้วสคริปต์ตายทั้งที่คำสั่งสำเร็จ จึงเช็ค $LASTEXITCODE เองทุกจุด
$ErrorActionPreference = "Continue"
$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)

# ---------- เวอร์ชัน ----------
if (-not $Version) {
    $iss = Get-Content (Join-Path $root "build\CZ-UPSCALER.iss") -Encoding UTF8
    $m = [regex]::Match(($iss -join "`n"), 'MyAppVersion\s+"([^"]+)"')
    if (-not $m.Success) { Write-Error "หา MyAppVersion ใน build\CZ-UPSCALER.iss ไม่เจอ"; exit 1 }
    $Version = $m.Groups[1].Value
}
if (-not $WebMainDir) { $WebMainDir = Join-Path $root "Web-Main" }
if (-not $WebAppDir)  { $WebAppDir  = Join-Path $root "WEB" }
if (-not $SyncRoot)   { $SyncRoot   = Join-Path $env:USERPROFILE ".cztools-sync" }

function Sync-Repo {
    param([string]$Name, [string]$Repo, [string]$Src, [string]$CommitMsg)
    $dst = Join-Path $SyncRoot $Name
    if (-not (Test-Path (Join-Path $Src "README-DEPLOY.md")) -and -not (Test-Path (Join-Path $Src "package.json"))) {
        Write-Warning "ข้าม ${Name}: ไม่เจอโฟลเดอร์ต้นทาง $Src"
        return
    }
    if (Test-Path (Join-Path $dst ".git")) {
        git -C $dst fetch origin main 2>&1 | Out-Null
        if ($LASTEXITCODE -ne 0) { Write-Error "fetch $Name ไม่สำเร็จ"; return }
        git -C $dst reset --hard origin/main 2>&1 | Out-Null
    } else {
        New-Item -ItemType Directory -Force -Path (Split-Path -Parent $dst) | Out-Null
        git clone --quiet $Repo $dst 2>&1 | Out-Null
        if ($LASTEXITCODE -ne 0) { Write-Error "clone $Name ไม่สำเร็จ"; return }
    }
    robocopy $Src $dst /MIR /XD node_modules .next .data .git /XF next-env.d.ts *.tsbuildinfo /NFL /NDL /NJH 2>&1 | Out-Null
    if ($LASTEXITCODE -ge 8) { Write-Error "robocopy $Name failed ($LASTEXITCODE)"; return }
    git -C $dst add -A 2>&1 | Out-Null
    $diff = git -C $dst status --porcelain
    if (-not $diff) { Write-Output "${Name}: ไม่มีอะไรเปลี่ยน — ข้าม"; return }
    git -C $dst -c core.safecrlf=false commit -m $CommitMsg 2>&1 | Out-Null
    if ($LASTEXITCODE -ne 0) { Write-Error "commit $Name ไม่สำเร็จ"; return }
    git -C $dst push origin main 2>&1 | Out-Null
    if ($LASTEXITCODE -ne 0) { Write-Error "push $Name ไม่สำเร็จ — ตรวจ credential GitHub"; return }
    Write-Output "✅ ${Name}: push สำเร็จ ($(@($diff).Count) ไฟล์เปลี่ยน)"
}

# ---------- 1) เว็บหลัก cz-tools.xyz ----------
Sync-Repo -Name "cztools-main" -Repo "https://github.com/CRXZYBOY1/cztools-main.git" `
    -Src $WebMainDir -CommitMsg "sync CZ-UPSCALER v$Version"

# ---------- 2) เว็บ /upscaler — อัปเดตเลขเวอร์ชันในไฟล์ก่อน ----------
$jsFile = Join-Path $WebAppDir "js\main.js"
$htmlFile = Join-Path $WebAppDir "index.html"
if (Test-Path $jsFile) {
    # ตั้ง CONFIG.version + downloadUrl (เฉพาะบล็อก CONFIG ตัวแรกเท่านั้น) ให้ชี้ release เวอร์ชันนี้
    $js = Get-Content $jsFile -Raw -Encoding UTF8
    $js = $js -replace '(?s)(const CONFIG = \{[^}]*?version:\s*")[0-9.]+(")', "`${1}$Version`$2"
    $url = "https://github.com/CRXZYBOY1/AI-Image-Upscaler/releases/download/v$Version/CZ-UPSCALER-Setup-$Version.exe"
    $js = $js -replace '(?s)(const CONFIG = \{[^}]*?downloadUrl:\s*")[^"]*(")', "`${1}$url`$2"
    # อัปเดตเลขเวอร์ชันของ VERSIONS เฉพาะ entry แรก (latest) — ประวัติเก่าอย่าแตะ
    $js = $js -replace 'const VERSIONS = \[\s*\{\s*version:\s*"[0-9.]+"', "const VERSIONS = [`r`n  {`r`n    version: `"$Version`""
    [IO.File]::WriteAllText($jsFile, $js, [Text.UTF8Encoding]::new($false))
    if (Test-Path $htmlFile) {
        $html = Get-Content $htmlFile -Raw -Encoding UTF8
        $html = $html -replace '(hero-version">)[0-9.]+(<)', "`${1}$Version`$2"
        $html = $html -replace '(frame-title">CZ-UPSCALER · v)[0-9.]+(<)', "`${1}$Version`$2"
        $html = $html -replace '(dl-version">CZ-UPSCALER v)[0-9.]+(<)', "`${1}$Version`$2"
        $html = $html -replace '(foot-version">)[0-9.]+(<)', "`${1}$Version`$2"
        [IO.File]::WriteAllText($htmlFile, $html, [Text.UTF8Encoding]::new($false))
    }
    Write-Output "อัปเดตเลขเวอร์ชันใน WEB/ เป็น v$Version แล้ว"
}
Sync-Repo -Name "czupcaler-web" -Repo "https://github.com/CRXZYBOY1/czupcaler-web.git" `
    -Src $WebAppDir -CommitMsg "v${Version}: auto-sync จาก release"

Write-Output "หมายเหตุ: Coolify ต้องกด Deploy (หรือตั้ง auto-deploy) เพื่อให้เว็บขึ้นเวอร์ชันใหม่"
