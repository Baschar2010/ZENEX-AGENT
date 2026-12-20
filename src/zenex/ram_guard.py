"""RAM measurement and budget enforcement for the full ZENEX process tree.

Designed for 16 GB Windows systems without a dedicated NVIDIA GPU (e.g.
AMD Ryzen 5 7530U with integrated Radeon). Target budget: <= 8 GB total RSS
across the running ZENEX server, desktop tray app, and any child processes.
"""

from __future__ import annotations

import gc
import os
import threading
import time
from dataclasses import asdict, dataclass
from typing import Any

from zenex import DEFAULT_RAM_BUDGET_MB, DEFAULT_RAM_HARD_MB, DEFAULT_RAM_WARN_MB

_INFERENCE_LOCK = threading.Semaphore(
    max(1, int(os.environ.get("ZENEX_MAX_CONCURRENT_INFERENCE", "1")))
)
_LAST_SNAPSHOT: dict[str, Any] | None = None
_LAST_TS = 0.0
_CACHE_TTL_S = 2.0


@dataclass
class ProcessMemory:
    pid: int
    name: str
    rss_mb: float


@dataclass
class MemoryReport:
    total_process_rss_mb: float
    budget_mb: int
    warn_mb: int
    hard_mb: int
    status: str  # "ok" | "warn" | "critical"
    system_total_mb: float
    system_available_mb: float
    system_used_pct: float
    process_count: int
    processes: list[dict[str, Any]]
    measured_at: float


def get_ram_budget_mb() -> int:
    raw = os.environ.get("ZENEX_RAM_BUDGET_MB", "")
    return int(raw) if raw.isdigit() and int(raw) >= 1024 else DEFAULT_RAM_BUDGET_MB


def get_inference_semaphore() -> threading.Semaphore:
    """Limits concurrent inference calls to prevent RAM spikes on 16 GB machines."""
    return _INFERENCE_LOCK


def measure_memory(force: bool = False) -> MemoryReport:
    """Measure RSS of the current process and all descendant processes."""
    global _LAST_SNAPSHOT, _LAST_TS
    now = time.time()
    if not force and _LAST_SNAPSHOT is not None and (now - _LAST_TS) < _CACHE_TTL_S:
        return MemoryReport(**_LAST_SNAPSHOT)

    budget_mb = get_ram_budget_mb()
    warn_mb = min(DEFAULT_RAM_WARN_MB, int(budget_mb * 0.8125))
    hard_mb = min(DEFAULT_RAM_HARD_MB, int(budget_mb * 0.9375))

    procs: list[ProcessMemory] = []
    total_rss = 0.0
    sys_total = 0.0
    sys_avail = 0.0
    sys_pct = 0.0

    try:
        import psutil

        vm = psutil.virtual_memory()
        sys_total = round(vm.total / (1024 * 1024), 1)
        sys_avail = round(vm.available / (1024 * 1024), 1)
        sys_pct = round(vm.percent, 1)

        root = psutil.Process(os.getpid())
        candidates = [root]
        try:
            candidates.extend(root.children(recursive=True))
        except (psutil.Error, OSError):
            pass

        seen: set[int] = set()
        for p in candidates:
            if p.pid in seen:
                continue
            seen.add(p.pid)
            try:
                rss = p.memory_info().rss / (1024 * 1024)
                name = p.name()
                total_rss += rss
                procs.append(ProcessMemory(pid=p.pid, name=name, rss_mb=round(rss, 1)))
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
    except Exception:
        pass

    procs.sort(key=lambda x: x.rss_mb, reverse=True)
    total_rss = round(total_rss, 1)

    if total_rss >= hard_mb:
        status = "critical"
    elif total_rss >= warn_mb:
        status = "warn"
    else:
        status = "ok"

    report = MemoryReport(
        total_process_rss_mb=total_rss,
        budget_mb=budget_mb,
        warn_mb=warn_mb,
        hard_mb=hard_mb,
        status=status,
        system_total_mb=sys_total,
        system_available_mb=sys_avail,
        system_used_pct=sys_pct,
        process_count=len(procs),
        processes=[asdict(p) for p in procs[:20]],
        measured_at=now,
    )
    _LAST_SNAPSHOT = asdict(report)
    _LAST_TS = now
    return report


def can_load_local_model(estimated_model_mb: int = 2200) -> tuple[bool, str]:
    """Check whether loading a local model stays within RAM safety bounds."""
    report = measure_memory(force=True)
    projected = report.total_process_rss_mb + estimated_model_mb
    if projected > report.hard_mb:
        return (
            False,
            f"Lokales Modell ({estimated_model_mb} MB) würde RAM-Limit überschreiten "
            f"({report.total_process_rss_mb:.0f} MB aktiv + {estimated_model_mb} MB > {report.hard_mb} MB). "
            "Nutze stattdessen einen kostenlosen Cloud-Anbieter.",
        )
    if report.system_available_mb and (report.system_available_mb - estimated_model_mb) < 1536:
        return (
            False,
            f"Zu wenig freier System-RAM ({report.system_available_mb:.0f} MB verfügbar). "
            "Mindestens 1,5 GB Puffer für Windows bleiben reserviert.",
        )
    return True, f"OK ({projected:.0f} MB / {report.budget_mb} MB Budget)"


def release_unused_memory() -> dict[str, Any]:
    """Trigger Python garbage collection and report freed memory."""
    before = measure_memory(force=True).total_process_rss_mb
    collected = gc.collect()
    after = measure_memory(force=True).total_process_rss_mb
    return {
        "collected_objects": collected,
        "before_mb": before,
        "after_mb": after,
        "delta_mb": round(before - after, 1),
    }


def apply_low_ram_defaults() -> None:
    """Apply conservative defaults tailored for CPU / AMD iGPU 16 GB Windows PCs."""
    defaults = {
        "ZENEX_RAM_BUDGET_MB": str(DEFAULT_RAM_BUDGET_MB),
        "ZENEX_MAX_CONCURRENT_INFERENCE": "1",
        "ULTRON_NUM_CTX": "4096",
        "ULTRON_NUM_GPU": "0",
        "OLLAMA_MAX_LOADED_MODELS": "1",
        "OLLAMA_NUM_PARALLEL": "1",
        "OMP_NUM_THREADS": "4",
        "OPENBLAS_NUM_THREADS": "4",
        "UV_NO_SYNC": "1",
        "OMNIROUTE_SERVER_HOST": "127.0.0.1",
    }
    for key, value in defaults.items():
        os.environ.setdefault(key, value)
