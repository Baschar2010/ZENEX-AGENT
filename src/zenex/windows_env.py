"""Windows development toolchain discovery (cached, no cloud calls)."""

from __future__ import annotations

import os
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

_CACHE: dict[str, Any] | None = None
_CACHE_TS = 0.0
_TTL_S = 60.0
_NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _probe_cmd(name: str, args: list[str]) -> dict[str, Any]:
    path = shutil.which(name)
    if not path:
        return {"available": False, "path": None, "version": None}
    version = None
    try:
        proc = subprocess.run(
            [path, *args],
            capture_output=True,
            text=True,
            timeout=3,
            creationflags=_NOWIN,
        )
        out = (proc.stdout or proc.stderr or "").strip().splitlines()
        if out:
            version = out[0][:120]
    except Exception:
        pass
    return {"available": True, "path": path, "version": version}


def _find_android_sdk() -> str | None:
    for var in ("ANDROID_HOME", "ANDROID_SDK_ROOT"):
        val = os.environ.get(var)
        if val and Path(val).is_dir():
            return val
    local = Path(os.environ.get("LOCALAPPDATA", "")) / "Android" / "Sdk"
    return str(local) if local.is_dir() else None


def _find_android_studio() -> str | None:
    candidates = [
        Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Android" / "Android Studio" / "bin" / "studio64.exe",
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Android Studio" / "bin" / "studio64.exe",
    ]
    for c in candidates:
        if c.is_file():
            return str(c)
    return None


def detect_windows_tools(force: bool = False) -> dict[str, Any]:
    """Detect locally installed Windows development tools."""
    global _CACHE, _CACHE_TS
    now = time.time()
    if not force and _CACHE is not None and (now - _CACHE_TS) < _TTL_S:
        return _CACHE

    android_sdk = _find_android_sdk()
    android_studio = _find_android_studio()

    result = {
        "os": os.name,
        "powershell": _probe_cmd("powershell", ["-NoProfile", "-Command", "$PSVersionTable.PSVersion.ToString()"]),
        "cmd": _probe_cmd("cmd", ["/c", "ver"]),
        "python": _probe_cmd("python", ["--version"]),
        "git": _probe_cmd("git", ["--version"]),
        "node": _probe_cmd("node", ["--version"]),
        "npm": _probe_cmd("npm", ["--version"]),
        "java": _probe_cmd("java", ["-version"]),
        "gradle": _probe_cmd("gradle", ["--version"]),
        "adb": _probe_cmd("adb", ["version"]),
        "ollama": _probe_cmd("ollama", ["--version"]),
        "android_sdk": {"available": bool(android_sdk), "path": android_sdk},
        "android_studio": {"available": bool(android_studio), "path": android_studio},
    }
    _CACHE = result
    _CACHE_TS = now
    return result
