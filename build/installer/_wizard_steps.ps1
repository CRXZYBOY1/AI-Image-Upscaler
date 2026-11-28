param([string]$Step = "welcome")
# Captures the CZ-UPSCALER installer wizard pages without stealing focus.
# Buttons are driven with BM_CLICK posted straight to the control handles.

$ErrorActionPreference = "Stop"
$sig = @'
[DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr hwnd, IntPtr hdc, uint flags);
[DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
[DllImport("user32.dll")] public static extern bool PostMessage(IntPtr h, uint m, IntPtr w, IntPtr l);
[DllImport("user32.dll")] public static extern IntPtr FindWindowEx(IntPtr parent, IntPtr after, string cls, string win);
[DllImport("user32.dll")] public static extern int GetWindowText(IntPtr h, System.Text.StringBuilder sb, int max);
[DllImport("user32.dll")] public static extern int GetClassName(IntPtr h, System.Text.StringBuilder sb, int max);
[DllImport("user32.dll")] public static extern bool EnumChildWindows(IntPtr parent, EnumProc cb, IntPtr l);
public delegate bool EnumProc(IntPtr h, IntPtr l);
public struct RECT { public int Left, Top, Right, Bottom; }
'@
$t = @(Add-Type -MemberDefinition $sig -Name Win3 -Namespace N3 -PassThru)[0]

function Save-Window([IntPtr]$hwnd, [string]$path) {
    $r = New-Object N3.Win3+RECT
    [void]$t::GetWindowRect($hwnd, [ref]$r)
    $w = $r.Right - $r.Left; $h = $r.Bottom - $r.Top
    $bmp = New-Object System.Drawing.Bitmap($w, $h)
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $hdc = $g.GetHdc()
    [void]$t::PrintWindow($hwnd, $hdc, 2)
    $g.ReleaseHdc($hdc); $g.Dispose()
    $bmp.Save($path, [System.Drawing.Imaging.ImageFormat]::Png)
    $bmp.Dispose()
    Write-Output "saved $path ${w}x${h}"
}

function Get-Buttons([IntPtr]$hwnd) {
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
    $script:list = @()
    [void]$t::EnumChildWindows($hwnd, $cb, [IntPtr]::Zero)
    return $script:list
}

Add-Type -AssemblyName System.Drawing
$prog = Get-Process "CZ-UPSCALER-Setup-*" -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowHandle -ne 0 } | Select-Object -First 1
if (-not $prog) { Write-Output "NO-WINDOW"; exit 1 }
$hwnd = $prog.MainWindowHandle
Start-Sleep -Milliseconds 800

switch ($Step) {
    "welcome" {
        Save-Window $hwnd "C:\Users\CRXZY\Desktop\AI Image Upscaler\build\installer\_shot_welcome.png"
    }
    "license" {
        $acc = (Get-Buttons $hwnd) | Where-Object { $_.Text -match "accept|ยอมรับ" } | Select-Object -First 1
        if ($acc) { [void]$t::PostMessage($acc.H, 0x00F5, [IntPtr]::Zero, [IntPtr]::Zero) }  # BM_CLICK accept radio
        Start-Sleep -Milliseconds 1200
        $next = (Get-Buttons $hwnd) | Where-Object { $_.Text -match "Next|ถัดไป" } | Select-Object -First 1
        if (-not $next) { Write-Output "NO-NEXT-BTN"; Get-Buttons $hwnd | ForEach-Object { Write-Output ("btn[" + $_.Text + "]") }; exit 1 }
        [void]$t::PostMessage($next.H, 0x00F5, [IntPtr]::Zero, [IntPtr]::Zero)  # BM_CLICK
        Start-Sleep -Milliseconds 1800
        Save-Window $hwnd "C:\Users\CRXZY\Desktop\AI Image Upscaler\build\installer\_shot_license.png"
    }
    "dir" {
        $next = (Get-Buttons $hwnd) | Where-Object { $_.Text -match "Next|ถัดไป" } | Select-Object -First 1
        if ($next) { [void]$t::PostMessage($next.H, 0x00F5, [IntPtr]::Zero, [IntPtr]::Zero) }
        Start-Sleep -Milliseconds 1800
        Save-Window $hwnd "C:\Users\CRXZY\Desktop\AI Image Upscaler\build\installer\_shot_dir.png"
    }
    "tasks" {
        $next = (Get-Buttons $hwnd) | Where-Object { $_.Text -match "Next|ถัดไป" } | Select-Object -First 1
        if ($next) { [void]$t::PostMessage($next.H, 0x00F5, [IntPtr]::Zero, [IntPtr]::Zero) }
        Start-Sleep -Milliseconds 1800
        Save-Window $hwnd "C:\Users\CRXZY\Desktop\AI Image Upscaler\build\installer\_shot_tasks.png"
    }
    "ready" {
        $next = (Get-Buttons $hwnd) | Where-Object { $_.Text -match "Next|ถัดไป" } | Select-Object -First 1
        if ($next) { [void]$t::PostMessage($next.H, 0x00F5, [IntPtr]::Zero, [IntPtr]::Zero) }
        Start-Sleep -Milliseconds 1800
        Save-Window $hwnd "C:\Users\CRXZY\Desktop\AI Image Upscaler\build\installer\_shot_ready.png"
    }
    "install" {
        $btn = (Get-Buttons $hwnd) | Where-Object { $_.Text -match "Install|ติดตั้ง" } | Select-Object -First 1
        if (-not $btn) { Write-Output "NO-INSTALL-BTN"; Get-Buttons $hwnd | ForEach-Object { Write-Output ("btn[" + $_.Text + "]") }; exit 1 }
        [void]$t::PostMessage($btn.H, 0x00F5, [IntPtr]::Zero, [IntPtr]::Zero)
        Start-Sleep -Milliseconds 1800
        Save-Window $hwnd "C:\Users\CRXZY\Desktop\AI Image Upscaler\build\installer\_shot_installing.png"
        Write-Output "install-clicked"
    }
    "finished" {
        Start-Sleep -Seconds 5
        $p2 = Get-Process "CZ-UPSCALER-Setup-*" -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowHandle -ne 0 } | Select-Object -First 1
        if ($p2) { Save-Window $p2.MainWindowHandle "C:\Users\CRXZY\Desktop\AI Image Upscaler\build\installer\_shot_finished.png" } else { Write-Output "no-setup-window" }
    }
    "finish" {
        $btn = (Get-Buttons $hwnd) | Where-Object { $_.Text -match "Finish" } | Select-Object -First 1
        if (-not $btn) { Write-Output "NO-FINISH-BTN"; exit 1 }
        [void]$t::PostMessage($btn.H, 0x00F5, [IntPtr]::Zero, [IntPtr]::Zero)
        Start-Sleep -Milliseconds 1800
        Write-Output "finish-clicked"
    }
    "buttons" {
        Get-Buttons $hwnd | ForEach-Object { Write-Output ("btn[" + $_.Text + "]") }
    }
    "cancel" {
        [void]$t::PostMessage($hwnd, 0x0010, [IntPtr]::Zero, [IntPtr]::Zero)  # WM_CLOSE
        Start-Sleep -Milliseconds 1200
        # Exit-setup confirmation dialog is its own window
        $p2 = Get-Process "CZ-UPSCALER-Setup-*" | Where-Object { $_.MainWindowHandle -ne 0 } | Select-Object -First 1
        if ($p2) {
            $btns = Get-Buttons $p2.MainWindowHandle
            $yes = $btns | Where-Object { $_.Text -match "Yes|ใช่" } | Select-Object -First 1
            if ($yes) { [void]$t::PostMessage($yes.H, 0x00F5, [IntPtr]::Zero, [IntPtr]::Zero) }
        }
        Start-Sleep -Milliseconds 800
        Write-Output "cancelled"
    }
}
