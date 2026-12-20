"""Universal hardware detection and capability tiering for Windows PCs.

Determines CPU, architecture (x64/ARM64), cores, RAM, GPU/VRAM, free disk
space, OS version, acceleration backends, and the safe local model tier so
ZENEX AGENT never downloads or starts oversized models.
"""

from __future__ import annotations

import os
import platform
import shutil
import subprocess
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

_NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_CACHE: dict[str, Any] | None = None
_CACHE_TS = 0.0
_TTL_S = 60.0


@dataclass
class HardwareProfile:
    os_name: str
    os_version: str
    architecture: str  # "x64" | "ARM64" | other
    cpu_name: str
    cpu_physical_cores: int
    cpu_logical_cores: int
    ram_total_mb: float
    ram_available_mb: float
    disk_free_gb: float
    disk_total_gb: float
    gpus: list[dict[str, Any]]
    has_nvidia_gpu: bool
    has_amd_gpu: bool
    acceleration: list[str]
    tier: str  # "ultra_low" | "low" | "mid" | "high"
    max_recommended_model_mb: int
    max_recommended_params_b: float
    tier_reason: str
    detected_at: float


def _normalize_arch(raw: str) -> str:
    low = (raw or "").lower()
    if low in ("amd64", "x86_64", "x64"):
        return "x64"
    if low in ("arm64", "aarch64"):
        return "ARM64"
    return raw or "unknown"


def _probe_cpu_and_gpus_windows() -> tuple[str, list[dict[str, Any]]]:
    """Read CPU name and GPU info without requiring admin rights or C extensions."""
    cpu_name = platform.processor() or "Unknown CPU"
    gpus: list[dict[str, Any]] = []
    if os.name != "nt":
        return cpu_name, gpus
    ps = (
        "$cpu = (Get-CimInstance Win32_Processor -ErrorAction SilentlyContinue | Select-Object -First 1 -ExpandProperty Name); "
        "$gpu = @(Get-CimInstance Win32_VideoController -ErrorAction SilentlyContinue | ForEach-Object { "
        "@{ name = $_.Name; vram_mb = [math]::Round(($_.AdapterRAM / 1MB), 0) } }); "
        "@{ cpu = $cpu; gpus = $gpu } | ConvertTo-Json -Compress"
    )
    try:
        import json

        proc = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
            creationflags=_NOWIN,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            data = json.loads(proc.stdout.strip())
            if data.get("cpu"):
                cpu_name = str(data["cpu"]).strip()
            raw_gpus = data.get("gpus") or []
            if isinstance(raw_gpus, dict):
                raw_gpus = [raw_gpus]
            for g in raw_gpus:
                name = str(g.get("name", "")).strip()
                if name:
                    gpus.append({"name": name, "vram_mb": float(g.get("vram_mb") or 0)})
    except Exception:
        pass
    return cpu_name, gpus


def _classify_tier(
    ram_total_mb: float,
    disk_free_gb: float,
    has_nvidia: bool,
    gpus: list[dict[str, Any]],
) -> tuple[str, int, float, str]:
    max_vram_mb = max((float(g.get("vram_mb") or 0) for g in gpus), default=0.0)
    dedicated_ok = has_nvidia and max_vram_mb >= 6000

    if disk_free_gb < 3.0:
        return (
            "ultra_low",
            600,
            0.5,
            f"Sehr wenig freier Speicherplatz ({disk_free_gb:.1f} GB). Nur Mini-Modelle oder kostenlose Cloud-Alternative empfohlen.",
        )
    if dedicated_ok and ram_total_mb >= 20000:
        return (
            "high",
            5500,
            8.0,
            f"Dedizierte NVIDIA-GPU ({max_vram_mb:.0f} MB VRAM) und {ram_total_mb / 1024:.1f} GB RAM — größere quantisierte Modelle geeignet.",
        )
    if ram_total_mb >= 24000 and disk_free_gb >= 15.0:
        return (
            "high",
            5200,
            7.0,
            f"{ram_total_mb / 1024:.1f} GB RAM verfügbar — 7B Q4-Modelle im 8-GB-Zielbudget nutzbar.",
        )
    if ram_total_mb >= 12000 and disk_free_gb >= 6.0:
        return (
            "mid",
            3200,
            4.0,
            f"Mittelklasse-System ({ram_total_mb / 1024:.1f} GB RAM) — effiziente quantisierte 1,5B–3B Q4-Modelle empfohlen (Ziel ≤ 8 GB Gesamt-RAM).",
        )
    if ram_total_mb >= 7500 and disk_free_gb >= 4.0:
        return (
            "low",
            1600,
            1.7,
            f"Begrenzter RAM ({ram_total_mb / 1024:.1f} GB) — kompakte 0,5B–1,5B Q4-Modelle empfohlen.",
        )
    return (
        "ultra_low",
        900,
        0.6,
        f"Schwache Hardware ({ram_total_mb / 1024:.1f} GB RAM) — lokale KI stark eingeschränkt, kostenlose Cloud-Alternative verfügbar.",
    )


def detect_hardware(target_dir: str | Path | None = None, force: bool = False) -> HardwareProfile:
    """Detect hardware profile once and cache briefly to avoid redundant probes."""
    global _CACHE, _CACHE_TS
    now = time.time()
    if not force and _CACHE is not None and (now - _CACHE_TS) < _TTL_S:
        return HardwareProfile(**_CACHE)

    arch = _normalize_arch(os.environ.get("PROCESSOR_ARCHITECTURE") or platform.machine())
    cpu_name, gpus = _probe_cpu_and_gpus_windows()

    ram_total_mb = 0.0
    ram_avail_mb = 0.0
    phys_cores = os.cpu_count() or 1
    log_cores = os.cpu_count() or 1

    try:
        import psutil

        vm = psutil.virtual_memory()
        ram_total_mb = round(vm.total / (1024 * 1024), 1)
        ram_avail_mb = round(vm.available / (1024 * 1024), 1)
        phys_cores = psutil.cpu_count(logical=False) or phys_cores
        log_cores = psutil.cpu_count(logical=True) or log_cores
    except Exception:
        pass

    check_path = Path(target_dir) if target_dir else Path.home()
    try:
        usage = shutil.disk_usage(check_path if check_path.exists() else Path.cwd())
        disk_free_gb = round(usage.free / (1024**3), 2)
        disk_total_gb = round(usage.total / (1024**3), 2)
    except Exception:
        disk_free_gb = 0.0
        disk_total_gb = 0.0

    gpu_names = " ".join(g.get("name", "") for g in gpus).lower()
    has_nvidia = "nvidia" in gpu_names or "geforce" in gpu_names or "rtx" in gpu_names or "gtx" in gpu_names
    has_amd = "amd" in gpu_names or "radeon" in gpu_names

    accel = ["cpu"]
    if has_nvidia:
        accel.append("cuda")
    if has_amd:
        accel.extend(["vulkan", "directml"])
    elif os.name == "nt":
        accel.append("directml")

    tier, max_model_mb, max_params_b, reason = _classify_tier(
        ram_total_mb=ram_total_mb,
        disk_free_gb=disk_free_gb,
        has_nvidia=has_nvidia,
        gpus=gpus,
    )

    profile = HardwareProfile(
        os_name=platform.system(),
        os_version=platform.version(),
        architecture=arch,
        cpu_name=cpu_name,
        cpu_physical_cores=phys_cores,
        cpu_logical_cores=log_cores,
        ram_total_mb=ram_total_mb,
        ram_available_mb=ram_avail_mb,
        disk_free_gb=disk_free_gb,
        disk_total_gb=disk_total_gb,
        gpus=gpus,
        has_nvidia_gpu=has_nvidia,
        has_amd_gpu=has_amd,
        acceleration=accel,
        tier=tier,
        max_recommended_model_mb=max_model_mb,
        max_recommended_params_b=max_params_b,
        tier_reason=reason,
        detected_at=now,
    )
    _CACHE = asdict(profile)
    _CACHE_TS = now
    return profile
