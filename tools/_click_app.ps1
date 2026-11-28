param(
    [string]$ProcessName = "CZUpscaler",
    [string]$Match = "",
    [string]$Shot = ""
)
# Generic window helper: enumerate button-like children of a process window,
# optionally click the one whose text matches, optionally screenshot.
$ErrorActionPreference = "Stop"
$sig = @'
[DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr hwnd, IntPtr hdc, uint flags);
[DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
[DllImport("user32.dll")] public static extern bool PostMessage(IntPtr h, uint m, IntPtr w, IntPtr l);
[DllImport("user32.dll")] public static extern bool EnumChildWindows(IntPtr parent, EnumProc cb, IntPtr l);
public delegate bool EnumProc(IntPtr h, IntPtr l);
[DllImport("user32.dll")] public static extern int GetWindowText(IntPtr h, System.Text.StringBuilder sb, int max);
[DllImport("user32.dll")] public static extern int GetClassName(IntPtr h, System.Text.StringBuilder sb, int max);
public struct RECT { public int Left, Top, Right, Bottom; }
'@
$t = @(Add-Type -MemberDefinition $sig -Name WinQ -Namespace NQ -PassThru)[0]
Add-Type -AssemblyName System.Drawing

$p = Get-Process $ProcessName -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowHandle -ne 0 } | Select-Object -First 1
if (-not $p) { Write-Output "NO-WINDOW"; exit 1 }
$hwnd = $p.MainWindowHandle

$list = @()
$cb = {
    param([IntPtr]$h, [IntPtr]$l)
    $cls = New-Object System.Text.StringBuilder 256
    [void]$t::GetClassName($h, $cls, 256)
    $txt = New-Object System.Text.StringBuilder 256
    [void]$t::GetWindowText($h, $txt, 256)
    if ($cls.ToString() -match "Button" -and $txt.Length -gt 0) {
        $script:list += [PSCustomObject]@{ H = $h; Text = $txt.ToString() }
    }
    return $true
}
[void]$t::EnumChildWindows($hwnd, $cb, [IntPtr]::Zero)

if ($Shot -ne "") {
    $r = New-Object NQ.WinQ+RECT
    [void]$t::GetWindowRect($hwnd, [ref]$r)
    $w = $r.Right - $r.Left; $h2 = $r.Bottom - $r.Top
    $bmp = New-Object System.Drawing.Bitmap($w, $h2)
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $hdc = $g.GetHdc()
    [void]$t::PrintWindow($hwnd, $hdc, 2)
    $g.ReleaseHdc($hdc); $g.Dispose()
    $bmp.Save($Shot, [System.Drawing.Imaging.ImageFormat]::Png)
    $bmp.Dispose()
    Write-Output "saved $Shot ${w}x${h2}"
}

if ($Match -ne "") {
    $btn = $list | Where-Object { $_.Text -match $Match } | Select-Object -First 1
    if (-not $btn) { Write-Output "NO-MATCH"; $list | ForEach-Object { Write-Output ("btn[" + $_.Text + "]") }; exit 1 }
    [void]$t::PostMessage($btn.H, 0x00F5, [IntPtr]::Zero, [IntPtr]::Zero)  # BM_CLICK
    Write-Output ("clicked: " + $btn.Text)
} else {
    $list | ForEach-Object { Write-Output ("btn[" + $_.Text + "]") }
}
