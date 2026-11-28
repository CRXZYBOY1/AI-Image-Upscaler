"""Hardware / resource detection."""
from __future__ import annotations

import os
import shutil
from dataclasses import dataclass


@dataclass
class GpuInfo:
    index: int
    name: str
    total_vram_mb: int
    free_vram_mb: int


@dataclass
class Resources:
    cuda_available: bool
    gpus: list[GpuInfo]
    total_ram_mb: int
    free_ram_mb: int
    free_disk_mb: int
    torch_device: str  # "cuda:0" | "cpu"


def _free_ram() -> tuple[int, int]:
    try:
        import psutil  # optional

        vm = psutil.virtual_memory()
        return vm.total // 1048576, vm.available // 1048576
    except Exception:
        pass
    try:  # Windows ctypes fallback
        import ctypes

        class MEMSTATUSEX(ctypes.Structure):
            _fields_ = [
                ("dwLength", ctypes.c_ulong),
                ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong),
                ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong),
                ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong),
                ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
            ]

        m = MEMSTATUSEX()
        m.dwLength = ctypes.sizeof(MEMSTATUSEX)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
        return m.ullTotalPhys // 1048576, m.ullAvailPhys // 1048576
    except Exception:
        return 0, 0


def refresh_ram_only(res: Resources) -> Resources:
    """Cheap periodic refresh that never (re)imports torch.

    The status-bar timer calls this so it can never race a worker thread's
    first torch import (two concurrent first imports corrupt asyncio)."""
    res.total_ram_mb, res.free_ram_mb = _free_ram()
    return res


def detect() -> Resources:
    cuda = False
    gpus: list[GpuInfo] = []
    device = "cpu"
    try:
        import torch

        cuda = torch.cuda.is_available()
        if cuda:
            free, total = torch.cuda.mem_get_info()
            props = torch.cuda.get_device_properties(0)
            gpus.append(
                GpuInfo(0, props.name, total // 1048576, free // 1048576)
            )
            device = "cuda:0"
    except Exception:
        pass
    total_ram, free_ram = _free_ram()
    usage = shutil.disk_usage(os.environ.get("TEMP", "."))
    return Resources(
        cuda_available=cuda,
        gpus=gpus,
        total_ram_mb=total_ram,
        free_ram_mb=free_ram,
        free_disk_mb=usage.free // 1048576,
        torch_device=device,
    )


def auto_tile_size(vram_mb: int, scale: int) -> int:
    """Pick a tile edge that keeps the working tensor under ~40% VRAM."""
    if vram_mb <= 0:
        return 256
    budget = int(vram_mb * 0.40)  # MB for tile data
    # float32, 3 channels, plus working copies ~ x6 for ESRGAN
    per_pixel_bytes = 4 * 3 * 6
    edge = int((budget * 1048576 / per_pixel_bytes) ** 0.5)
    edge = max(128, min(1024, edge))
    # snap to multiple of 8
    return (edge // 8) * 8


def human_bytes(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024:
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} PB"
