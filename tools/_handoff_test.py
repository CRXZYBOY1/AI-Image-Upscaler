"""End-to-end test of the fixed update handoff: spawn PowerShell that waits
for THIS process to exit, then silently runs the real 1.1.0 installer."""
import os
import subprocess

installer = r"C:\Users\CRXZY\Desktop\AI Image Upscaler\build\release\CZ-UPSCALER-Setup-1.1.0.exe"
ps_cmd = (
    f"Wait-Process -Id {os.getpid()} -Timeout 60 -ErrorAction SilentlyContinue; "
    f"Start-Process -FilePath '{installer}' "
    f"-ArgumentList '/SILENT'"
)
subprocess.Popen(
    ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps_cmd],
    creationflags=subprocess.CREATE_NO_WINDOW,
    close_fds=True,
)
print("handoff armed from pid", os.getpid(), "- exiting now")
