"""Authorized project workspace tools & persistent task store for autonomous work.

Safety principles:
- Only explicitly authorized project roots can be read/written/executed against.
- Path traversal outside an authorized root is rejected.
- Destructive file deletions and risky shell commands require explicit approval.
- Outputs are passed through ``ultron.server.ultron_safety.redact`` to prevent leaks.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import threading
import time
import uuid
from collections import Counter
from pathlib import Path
from typing import Any

from ultron.core.paths import get_config_dir
from ultron.server.ultron_safety import log_action, redact

_LOCK = threading.Lock()
_NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
def _state_dir() -> Path:
    override = os.environ.get("ZENEX_STATE_DIR")
    return Path(override) if override else get_config_dir()


def _auth_file() -> Path:
    return _state_dir() / "zenex_authorized_dirs.json"


def _tasks_file() -> Path:
    return _state_dir() / "zenex_tasks.json"

_IGNORED_DIRS = frozenset(
    {".git", "node_modules", ".venv", "venv", "__pycache__", "dist", "build", ".gradle", ".idea"}
)

_DESTRUCTIVE_CMD_RE = re.compile(
    r"(?i)(\brm\s+-rf\b|\bremove-item\b.*-recurse|\bdel\s+/[sqf]|\brmdir\s+/s\b"
    r"|\bformat\s+[a-z]:|\bgit\s+push\b.*--force|\bgit\s+reset\s+--hard\b"
    r"|\bshutdown\b|\brestart-computer\b|\breg\s+delete\b|\bcurl\b.*\|\s*(sh|powershell|iex))"
)

_EXT_LANG = {
    ".py": "Python",
    ".ts": "TypeScript",
    ".tsx": "TypeScript/React",
    ".js": "JavaScript",
    ".jsx": "JavaScript/React",
    ".kt": "Kotlin",
    ".java": "Java",
    ".rs": "Rust",
    ".toml": "TOML",
    ".json": "JSON",
    ".md": "Markdown",
    ".ps1": "PowerShell",
    ".cmd": "Batch",
    ".css": "CSS",
    ".html": "HTML",
    ".gradle": "Gradle",
    ".xml": "XML",
}


def _read_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


# -- Authorized roots ----------------------------------------------------------------


def list_authorized_dirs() -> list[str]:
    return _read_json(_auth_file(), [])


def authorize_dir(path: str) -> str:
    resolved = str(Path(path).expanduser().resolve())
    if not Path(resolved).is_dir():
        raise ValueError(f"Verzeichnis existiert nicht: {resolved}")
    with _LOCK:
        dirs = list_authorized_dirs()
        if resolved not in dirs:
            dirs.append(resolved)
            _write_json(_auth_file(), dirs)
    try:
        log_action("zenex_authorize_dir", {"path": resolved}, "authorized", "api")
    except Exception:
        pass
    return resolved


def _ensure_in_authorized(root: str, rel_path: str = "") -> Path:
    root_resolved = Path(root).expanduser().resolve()
    allowed = [Path(d).resolve() for d in list_authorized_dirs()]
    if root_resolved not in allowed:
        raise PermissionError(f"Projektordner nicht autorisiert: {root_resolved}")
    target = (root_resolved / rel_path).resolve() if rel_path else root_resolved
    if not target.is_relative_to(root_resolved):
        raise PermissionError("Pfad außerhalb des autorisierten Projektordners abgelehnt.")
    return target


# -- Project & file operations -------------------------------------------------------


def analyze_project(root: str, max_files: int = 5000) -> dict[str, Any]:
    target = _ensure_in_authorized(root)
    langs: Counter[str] = Counter()
    manifests: list[str] = []
    file_count = 0
    truncated = False

    manifest_names = {
        "pyproject.toml",
        "package.json",
        "Cargo.toml",
        "build.gradle",
        "build.gradle.kts",
        "settings.gradle",
        "settings.gradle.kts",
        "requirements.txt",
        "README.md",
    }

    for dirpath, dirnames, filenames in os.walk(target):
        dirnames[:] = [d for d in dirnames if d not in _IGNORED_DIRS]
        for fn in filenames:
            file_count += 1
            if file_count > max_files:
                truncated = True
                break
            p = Path(dirpath) / fn
            ext = p.suffix.lower()
            if ext in _EXT_LANG:
                langs[_EXT_LANG[ext]] += 1
            if fn in manifest_names:
                manifests.append(str(p.relative_to(target)).replace("\\", "/"))
        if truncated:
            break

    return {
        "root": str(target),
        "file_count": min(file_count, max_files),
        "truncated": truncated,
        "languages": dict(langs.most_common(12)),
        "manifests": sorted(manifests)[:30],
    }


def read_project_file(root: str, rel_path: str, max_chars: int = 50000) -> dict[str, Any]:
    target = _ensure_in_authorized(root, rel_path)
    if not target.is_file():
        raise FileNotFoundError(f"Datei nicht gefunden: {rel_path}")
    text = target.read_text(encoding="utf-8", errors="replace")
    return {
        "path": rel_path,
        "size_bytes": target.stat().st_size,
        "truncated": len(text) > max_chars,
        "content": redact(text[:max_chars]),
    }


def write_project_file(root: str, rel_path: str, content: str) -> dict[str, Any]:
    target = _ensure_in_authorized(root, rel_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    try:
        log_action("zenex_write_file", {"path": str(target)}, f"{len(content)} chars", "api")
    except Exception:
        pass
    return {"path": rel_path, "bytes_written": len(content.encode("utf-8"))}


def delete_project_file(root: str, rel_path: str, confirmed: bool = False) -> dict[str, Any]:
    target = _ensure_in_authorized(root, rel_path)
    if not confirmed:
        return {
            "deleted": False,
            "requires_approval": True,
            "message": f"Löschen von '{rel_path}' erfordert ausdrückliche Freigabe (confirmed=true).",
        }
    if not target.is_file():
        raise FileNotFoundError(f"Datei nicht gefunden: {rel_path}")
    target.unlink()
    try:
        log_action("zenex_delete_file", {"path": str(target)}, "deleted", "api")
    except Exception:
        pass
    return {"deleted": True, "path": rel_path}


def is_command_destructive(command: str) -> bool:
    return bool(_DESTRUCTIVE_CMD_RE.search(command or ""))


def run_dev_command(
    root: str,
    command: str,
    shell: str = "powershell",
    timeout: int = 120,
    confirmed: bool = False,
) -> dict[str, Any]:
    target = _ensure_in_authorized(root)
    if is_command_destructive(command) and not confirmed:
        return {
            "executed": False,
            "requires_approval": True,
            "message": "Potenziell destruktiver Befehl erkannt — erfordert ausdrückliche Freigabe (confirmed=true).",
        }

    timeout = max(5, min(int(timeout), 300))
    if shell.lower() == "cmd":
        argv = ["cmd", "/c", command]
    else:
        argv = ["powershell", "-NoProfile", "-Command", command]

    started = time.time()
    try:
        proc = subprocess.run(
            argv,
            cwd=str(target),
            capture_output=True,
            text=True,
            timeout=timeout,
            creationflags=_NOWIN,
        )
        duration_s = round(time.time() - started, 2)
        stdout = redact((proc.stdout or "")[-20000:])
        stderr = redact((proc.stderr or "")[-10000:])
        try:
            log_action("zenex_run_command", {"cwd": str(target), "shell": shell}, f"exit {proc.returncode}", "api")
        except Exception:
            pass
        return {
            "executed": True,
            "exit_code": proc.returncode,
            "duration_s": duration_s,
            "stdout": stdout,
            "stderr": stderr,
        }
    except subprocess.TimeoutExpired:
        return {
            "executed": True,
            "exit_code": -1,
            "duration_s": float(timeout),
            "stdout": "",
            "stderr": f"Zeitüberschreitung nach {timeout} s.",
        }


# -- Persistent task queue (resume interrupted tasks) --------------------------------


def list_tasks() -> list[dict[str, Any]]:
    return _read_json(_tasks_file(), [])


def create_task(title: str, steps: list[str] | None = None, project_dir: str = "") -> dict[str, Any]:
    task = {
        "id": uuid.uuid4().hex[:12],
        "title": title.strip()[:200],
        "project_dir": project_dir,
        "status": "pending",
        "steps": [{"title": s.strip()[:200], "status": "pending"} for s in (steps or []) if s.strip()],
        "notes": "",
        "created_at": time.time(),
        "updated_at": time.time(),
    }
    with _LOCK:
        tasks = list_tasks()
        tasks.insert(0, task)
        _write_json(_tasks_file(), tasks[:200])
    return task


def update_task(task_id: str, patch: dict[str, Any]) -> dict[str, Any]:
    with _LOCK:
        tasks = list_tasks()
        for t in tasks:
            if t["id"] == task_id:
                for key in ("title", "status", "steps", "notes", "project_dir"):
                    if key in patch and patch[key] is not None:
                        t[key] = patch[key]
                t["updated_at"] = time.time()
                _write_json(_tasks_file(), tasks)
                return t
    raise KeyError(f"Aufgabe nicht gefunden: {task_id}")


def delete_task(task_id: str) -> bool:
    with _LOCK:
        tasks = list_tasks()
        filtered = [t for t in tasks if t["id"] != task_id]
        if len(filtered) == len(tasks):
            return False
        _write_json(_tasks_file(), filtered)
        return True
