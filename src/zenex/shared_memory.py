"""Persistent shared task memory across local models in ZENEX AGENT.

Ensures that when Model A hands a task over to Model B (or crashes mid-task),
Model B receives the exact structured progress state and continues right where
Model A stopped instead of starting over.
"""

from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path
from typing import Any

from ultron.core.paths import get_config_dir

_LOCK = threading.Lock()


def _memory_dir() -> Path:
    override = os.environ.get("ZENEX_STATE_DIR")
    base = Path(override) if override else get_config_dir()
    d = base / "zenex_memory"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _safe_task_path(task_id: str) -> Path:
    clean = "".join(c for c in task_id if c.isalnum() or c in ("-", "_"))[:64]
    if not clean:
        raise ValueError("Ungültige task_id")
    return _memory_dir() / f"{clean}.json"


def _default_record(task_id: str, original_goal: str = "", project_dir: str = "") -> dict[str, Any]:
    now = time.time()
    return {
        "task_id": task_id,
        "original_goal": original_goal,
        "project_dir": project_dir,
        "status": "in_progress",
        "active_model": "",
        "active_role": "",
        "progress_pct": 0,
        "steps_done": [],
        "analyzed_files": [],
        "modified_files": [],
        "created_files": [],
        "project_structure": {},
        "errors": [],
        "tests_run": [],
        "open_tasks": [],
        "next_steps": [],
        "decisions": [],
        "handoffs": [],
        "checkpoint_version": 1,
        "created_at": now,
        "updated_at": now,
    }


def _atomic_write(path: Path, data: dict[str, Any]) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def _merge_unique(existing: list[str], incoming: list[str]) -> list[str]:
    seen = set(existing)
    out = list(existing)
    for item in incoming:
        s = str(item).strip()
        if s and s not in seen:
            seen.add(s)
            out.append(s)
    return out


def init_memory(task_id: str, original_goal: str, project_dir: str = "", open_tasks: list[str] | None = None) -> dict[str, Any]:
    path = _safe_task_path(task_id)
    with _LOCK:
        if path.is_file():
            return json.loads(path.read_text(encoding="utf-8"))
        rec = _default_record(task_id, original_goal=original_goal, project_dir=project_dir)
        if open_tasks:
            rec["open_tasks"] = list(open_tasks)
        _atomic_write(path, rec)
        return rec


def get_memory(task_id: str) -> dict[str, Any]:
    path = _safe_task_path(task_id)
    if not path.is_file():
        raise KeyError(f"Kein gemeinsames Gedächtnis für Aufgabe '{task_id}' gefunden.")
    return json.loads(path.read_text(encoding="utf-8"))


def list_memories() -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for p in _memory_dir().glob("*.json"):
        try:
            records.append(json.loads(p.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            continue
    records.sort(key=lambda r: r.get("updated_at", 0), reverse=True)
    return records


def update_memory(task_id: str, patch: dict[str, Any]) -> dict[str, Any]:
    """Incrementally update shared task memory without losing previous model work."""
    path = _safe_task_path(task_id)
    with _LOCK:
        if path.is_file():
            rec = json.loads(path.read_text(encoding="utf-8"))
        else:
            rec = _default_record(task_id, original_goal=str(patch.get("original_goal", "")))

        for scalar in ("original_goal", "project_dir", "status", "active_model", "active_role"):
            if scalar in patch and patch[scalar] is not None:
                rec[scalar] = patch[scalar]

        if "progress_pct" in patch and patch["progress_pct"] is not None:
            rec["progress_pct"] = max(0, min(100, int(patch["progress_pct"])))

        if "project_structure" in patch and isinstance(patch["project_structure"], dict):
            rec["project_structure"] = patch["project_structure"]

        for unique_list in ("analyzed_files", "modified_files", "created_files"):
            if unique_list in patch and isinstance(patch[unique_list], list):
                rec[unique_list] = _merge_unique(rec.get(unique_list, []), patch[unique_list])

        for append_list in ("steps_done", "errors", "tests_run", "decisions"):
            if append_list in patch and isinstance(patch[append_list], list):
                existing = rec.get(append_list, [])
                for entry in patch[append_list]:
                    if entry not in existing:
                        existing.append(entry)
                rec[append_list] = existing[-200:]

        for replace_list in ("open_tasks", "next_steps"):
            if replace_list in patch and isinstance(patch[replace_list], list):
                rec[replace_list] = list(patch[replace_list])

        rec["checkpoint_version"] = int(rec.get("checkpoint_version", 1)) + 1
        rec["updated_at"] = time.time()
        _atomic_write(path, rec)
        return rec


def record_handoff(
    task_id: str,
    from_model: str,
    to_model: str,
    to_role: str,
    reason: str,
    summary: str = "",
) -> dict[str, Any]:
    path = _safe_task_path(task_id)
    with _LOCK:
        if not path.is_file():
            raise KeyError(f"Kein gemeinsames Gedächtnis für Aufgabe '{task_id}' gefunden.")
        rec = json.loads(path.read_text(encoding="utf-8"))
        handoff = {
            "from_model": from_model,
            "to_model": to_model,
            "to_role": to_role,
            "reason": reason,
            "summary": summary,
            "checkpoint_version": rec.get("checkpoint_version", 1),
            "ts": time.time(),
        }
        rec.setdefault("handoffs", []).append(handoff)
        rec["handoffs"] = rec["handoffs"][-100:]
        rec["active_model"] = to_model
        rec["active_role"] = to_role
        rec["checkpoint_version"] = int(rec.get("checkpoint_version", 1)) + 1
        rec["updated_at"] = time.time()
        _atomic_write(path, rec)
        return rec


def build_handoff_prompt(task_id: str) -> str:
    """Build a concise, deterministic handoff prompt so the next model continues seamlessly."""
    rec = get_memory(task_id)
    lines = [
        f"=== ZENEX AUFGABENÜBERGABE (Checkpoint v{rec.get('checkpoint_version', 1)}) ===",
        f"Aufgabe-ID: {rec['task_id']}",
        f"Ursprünglicher Auftrag: {rec.get('original_goal', '')}",
        f"Projektordner: {rec.get('project_dir', '(keiner)')}",
        f"Aktuelles Modell / Rolle: {rec.get('active_model', '')} ({rec.get('active_role', '')})",
        f"Fortschritt: {rec.get('progress_pct', 0)}%",
    ]
    if rec.get("steps_done"):
        lines.append("Bisher erledigte Schritte:")
        for s in rec["steps_done"][-12:]:
            lines.append(f"  - {s}")
    if rec.get("analyzed_files"):
        lines.append(f"Analysierte Dateien ({len(rec['analyzed_files'])}): " + ", ".join(rec["analyzed_files"][-15:]))
    if rec.get("modified_files"):
        lines.append(f"Geänderte Dateien ({len(rec['modified_files'])}): " + ", ".join(rec["modified_files"][-15:]))
    if rec.get("created_files"):
        lines.append(f"Erstellte Dateien ({len(rec['created_files'])}): " + ", ".join(rec["created_files"][-15:]))
    if rec.get("errors"):
        lines.append("Erkannte Fehler:")
        for e in rec["errors"][-8:]:
            lines.append(f"  - {e}")
    if rec.get("tests_run"):
        lines.append("Durchgeführte Tests:")
        for t in rec["tests_run"][-8:]:
            lines.append(f"  - {t}")
    if rec.get("decisions"):
        lines.append("Technische Entscheidungen:")
        for d in rec["decisions"][-8:]:
            lines.append(f"  - {d}")
    if rec.get("open_tasks"):
        lines.append("Offene Aufgaben:")
        for o in rec["open_tasks"][-10:]:
            lines.append(f"  - {o}")
    if rec.get("next_steps"):
        lines.append("Nächste notwendige Schritte:")
        for n in rec["next_steps"][-6:]:
            lines.append(f"  - {n}")
    if rec.get("handoffs"):
        last = rec["handoffs"][-1]
        lines.append(
            f"Letzte Übergabe: {last.get('from_model', '?')} -> {last.get('to_model', '?')} "
            f"({last.get('reason', '')}) {last.get('summary', '')}"
        )
    lines.append("ANWEISUNG: Beginne NICHT von vorne. Setze direkt bei den nächsten notwendigen Schritten fort.")
    return "\n".join(lines)
