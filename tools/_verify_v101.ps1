$p = Get-Process CZUpscaler -ErrorAction SilentlyContinue | Select-Object -First 1
if ($p) {
    Write-Output ("window: " + $p.MainWindowTitle)
    Write-Output ("path: " + $p.Path)
} else {
    Write-Output "no CZUpscaler process running"
}
$exe = "C:\Users\CRXZY\AppData\Local\CZ-UPSCALER\CZUpscaler.exe"
$f = Get-Item $exe
Write-Output ("exe modified: " + $f.LastWriteTime)
Write-Output ("exe size: " + $f.Length)
