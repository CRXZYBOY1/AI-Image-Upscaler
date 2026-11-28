"""Verify the _launch_update handoff mechanism outside the app.

Replicates production exactly: build the PowerShell command from
main_window._launch_update (Wait-Process on THIS pid, then Start-Process the
"installer", with the releases-page catch), then exit — the fake installer
must run only after exit.

  .venv/Scripts/python.exe tools/_handoff_check.py [--linger 3]
  then confirm the fake installer's log file appeared.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, ".")

import os
import subprocess
import sys
import time
from pathlib import Path

from app.core.constants import RELEASES_PAGE

HERE = Path(__file__).resolve().parent
LOG = HERE / "_handoff_setup_ran.txt"
LOG.unlink(missing_ok=True)

# fake installer: a .bat that leaves evidence it ran (named like the real thing)
fake = HERE / "CZ-UPSCALER-Setup-1.1.2-test.bat"
fake.write_text(f'@echo ran > "{LOG}"\n', encoding="ascii")

# ---- exactly what _launch_update builds (single quotes, try/catch included)
installer = str(fake).replace(chr(39), chr(39) * 2)
ps_cmd = (
    f"Wait-Process -Id {os.getpid()} -Timeout 60 -ErrorAction SilentlyContinue; "
    f"try {{ Start-Process -FilePath '{installer}' -ArgumentList '/SILENT' }} "
    f"catch {{ Start-Process '{RELEASES_PAGE}' }}"
)
subprocess.Popen(
    ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps_cmd],
    creationflags=subprocess.CREATE_NO_WINDOW,
    close_fds=True,
)

# production closes the window right after; --linger simulates a slower exit
if "--linger" in sys.argv:
    n = int(sys.argv[sys.argv.index("--linger") + 1])
    time.sleep(n)
    # while the app is still alive the installer must NOT have run yet
    if LOG.exists():
        raise SystemExit("FAIL: installer ran BEFORE the app exited")
    print(f"app still alive after {n}s, installer not launched yet — ok")

print("app exiting (pid %d) — handoff should run the installer now" % os.getpid())
