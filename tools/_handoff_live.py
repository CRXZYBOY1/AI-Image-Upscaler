"""Live end-to-end handoff test: call the REAL MainWindow._launch_update with
the REAL shipped installer, then exit like the app does. Expected chain:
script exits -> PowerShell sees the pid gone -> runs Setup-1.1.1.exe /SILENT
-> installs to %LOCALAPPDATA%\\CZ-UPSCALER -> [Run] relaunches CZUpscaler.exe.

  .venv/Scripts/python.exe tools/_handoff_live.py "build/release/CZ-UPSCALER-Setup-1.1.1.exe"
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, ".")

from app.ui.main_window import MainWindow  # noqa: E402


class _State:
    busy = False


class _StubWindow:
    """_launch_update only touches state.busy and close() when not busy."""
    state = _State()

    def close(self):
        print("app window closed (stub)")


installer = Path(sys.argv[1]).resolve()
print(f"handing off to: {installer.name} ({installer.stat().st_size / 2**30:.2f} GiB)")
MainWindow._launch_update(_StubWindow(), installer)
print("script exiting — installer should start after this process is gone")
