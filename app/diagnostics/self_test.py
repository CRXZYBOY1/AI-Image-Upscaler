"""Headless model self-test: load every installed model exactly like the app.

Run on a customer machine:  CZUpscaler.exe --self-test
(or in dev:  .venv\\Scripts\\python.exe -m app.diagnostics.self_test)

Writes a report to  %APPDATA%\\phantom-upscale\\logs\\self_test.txt  and to the
normal rotating log, so a screenshot or that one file is enough to diagnose
"model load failed" reports from the field.
"""
from __future__ import annotations

import logging
import os
import sys
import time
import traceback
from pathlib import Path

log = logging.getLogger(__name__)


def _report_path() -> Path:
    from app.core.constants import APP_ID

    base = Path(os.environ.get("APPDATA") or Path.home()) / APP_ID / "logs"
    base.mkdir(parents=True, exist_ok=True)
    return base / "self_test.txt"


def run_self_test() -> int:
    """Load every installed catalog model on CPU and (if available) CUDA.

    Returns 0 when everything loads, otherwise the number of failures.
    """
    from app.core.constants import APP_NAME, APP_VERSION
    from app.core.settings import Settings
    from app.model_manager.manager import BY_KEY, ModelManager

    lines: list[str] = []
    failures = 0

    def say(s: str = "") -> None:
        lines.append(s)
        print(s)
        log.info("self-test: %s", s)

    say(f"{APP_NAME} v{APP_VERSION} self-test  ({time.strftime('%Y-%m-%d %H:%M:%S')})")

    settings = Settings.load()
    model_dir = settings.model_dir()
    mgr = ModelManager(model_dir)
    say(f"model dir: {model_dir}")

    cuda_ok = False
    try:
        import torch

        cuda_ok = torch.cuda.is_available()
        say(f"torch {torch.__version__}  cuda={cuda_ok}")
        if cuda_ok:
            say(f"gpu: {torch.cuda.get_device_name(0)}  vram={torch.cuda.get_device_properties(0).total_memory // 1048576} MB")
    except Exception as e:
        say(f"torch import FAILED: {e}")
        failures += 1

    installed = [d for d in mgr.installed() if d.get("spec") is not None]
    say(f"installed models: {len(installed)}")

    for d in installed:
        key = d["spec"].key
        spec = d["spec"]
        path = Path(d["path"])
        say()
        say(f"[{key}]  {path.name}  {d['size_mb']} MB")
        # cheap integrity first: flag only gross mismatches (a truncated
        # download is far smaller; upstream size numbers drift by a bit)
        expect = spec.size_mb
        actual = path.stat().st_size / 1048576
        if expect and (actual < expect * 0.5 or actual > expect * 2.5):
            say(f"  SIZE SUSPICIOUS: expected ~{expect} MB, found {actual:.1f} MB")
            failures += 1
        elif spec.sha256:
            digest = mgr.sha256(path)
            if digest.lower() != spec.sha256.lower():
                say(f"  SHA256 MISMATCH: {digest[:16]}... != {spec.sha256[:16]}...")
                failures += 1
            else:
                say("  sha256 ok")
        else:
            say("  size ok (no published sha256)")

        for dev in ["cpu"] + (["cuda:0"] if cuda_ok else []):
            try:
                t0 = time.time()
                desc, model = mgr.load(key, dev, half=(dev != "cpu"))
                n_params = sum(p.numel() for p in model.parameters())
                say(f"  load on {dev}: OK  ({desc.architecture}, {n_params/1e6:.1f}M params, {time.time()-t0:.1f}s)")
            except Exception as e:
                failures += 1
                say(f"  load on {dev}: FAILED — {e}")
                tb = traceback.format_exc()
                for ln in tb.strip().splitlines()[-6:]:
                    say(f"    {ln}")
            finally:
                mgr.unload(key)

            # Loading a checkpoint proves nothing about running it: fp16 used to
            # fail on the very first tile (SwinIR) and the pipeline then pasted a
            # Lanczos resize instead of AI output, with no error shown.
            try:
                import numpy as np

                from app.ai_engine.engine import ModelRunner

                t0 = time.time()
                runner = ModelRunner(mgr, key, dev, half=(dev != "cpu"))
                probe = np.zeros((64, 64, 3), np.uint8)
                probe[16:48, 16:48] = 200
                out = runner(probe)
                note = " (fell back to fp32)" if runner.fp16_degraded else ""
                say(f"  run on {dev}: OK  {out.shape[1]}x{out.shape[0]} in {time.time()-t0:.1f}s{note}")
                del runner
            except Exception as e:
                failures += 1
                say(f"  run on {dev}: FAILED — {type(e).__name__}: {e}")
                for ln in traceback.format_exc().strip().splitlines()[-4:]:
                    say(f"    {ln}")
            finally:
                mgr.unload(key)

    # catalog models that were never downloaded
    missing = [k for k, s in BY_KEY.items() if not mgr.is_installed(k)]
    if missing:
        say()
        say(f"not downloaded (optional): {', '.join(missing)}")

    say()
    say(f"RESULT: {'PASS' if failures == 0 else f'FAIL ({failures})'}")

    report = _report_path()
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\nreport written: {report}")
    return failures


if __name__ == "__main__":
    sys.exit(run_self_test())