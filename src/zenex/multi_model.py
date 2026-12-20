"""Multi-model orchestrator with RAM-safe single-active-model switching and handoff.

Coordinates free local GGUF models (and transparent free-cloud fallback when a
PC cannot run local models), avoids unnecessary model switches, detects crashes
with cooldown, and hands off full shared task memory seamlessly.
"""

from __future__ import annotations

import threading
import time
from typing import Any

from zenex.hardware_detect import detect_hardware
from zenex.hf_manager import CURATED_CATALOG, list_installed_models
from zenex.ram_guard import can_load_local_model, release_unused_memory
from zenex.shared_memory import build_handoff_prompt, get_memory, record_handoff, update_memory

_LOCK = threading.Lock()
_FAILURE_COOLDOWN_S = 180.0

_STATE: dict[str, Any] = {
    "active_model": "",
    "active_role": "",
    "active_task_id": "",
    "loaded_at": 0.0,
    "switch_count": 0,
    "failures": [],  # recent failure events
    "cooldowns": {},  # model_id -> unix ts until cooled down
    "history": [],  # model switch & handoff timeline
}

_ROLE_KEYWORDS = {
    "android": ("android", "kotlin", "gradle", "apk", "jetpack", "compose", "activity", "manifest"),
    "web": ("website", "html", "css", "react", "vite", "frontend", "typescript", "javascript"),
    "testing": ("test", "pytest", "unittest", "vitest", "debug", "fehler", "bug", "fix", "crash"),
    "planning": ("plan", "analys", "architektur", "struktur", "zerleg", "roadmap", "entwurf"),
    "review": ("review", "prüf", "pruef", "kontroll", "abnahme", "qualität", "qualitaet", "gesamt"),
    "coding": ("code", "programm", "implement", "entwickl", "funktion", "modul", "klasse", "build"),
}


def infer_role_from_prompt(prompt: str) -> str:
    low = (prompt or "").lower()
    # Check explicit workflow phase verbs first so "plane die Android-App" routes to planning.
    for role in ("testing", "review", "planning", "android", "web", "coding"):
        if any(kw in low for kw in _ROLE_KEYWORDS[role]):
            return role
    return "fast_chat"


def _candidate_pool() -> list[dict[str, Any]]:
    """Installed models first; curated catalog metadata as fallback reference."""
    installed = list_installed_models()
    if installed:
        return [{**m, "installed": True} for m in installed]
    return [{**m, "installed": False} for m in CURATED_CATALOG]


def _is_cooled_down(model_id: str, now: float) -> bool:
    until = float(_STATE["cooldowns"].get(model_id, 0.0))
    return now >= until


def select_model(
    role: str | None = None,
    prompt: str = "",
    task_id: str = "",
    exclude: set[str] | None = None,
) -> dict[str, Any]:
    """Select the best fitting free local model while avoiding unnecessary switches."""
    resolved_role = role or infer_role_from_prompt(prompt)
    hw = detect_hardware()
    now = time.time()
    excluded = set(exclude or set())

    with _LOCK:
        active = _STATE["active_model"]
        # Avoid unnecessary switch if active model is healthy, fits role, and fits RAM.
        pool = _candidate_pool()
        active_entry = next((m for m in pool if m["id"] == active), None)
        if (
            active
            and active not in excluded
            and active_entry is not None
            and _is_cooled_down(active, now)
            and resolved_role in active_entry.get("roles", [])
        ):
            return {
                "selected_model": active,
                "role": resolved_role,
                "switched": False,
                "installed": bool(active_entry.get("installed")),
                "reason": "Aktives Modell passt zur Rolle — unnötiger Wechsel vermieden.",
                "hw_tier": hw.tier,
                "fallback_cloud": False,
            }

        eligible: list[dict[str, Any]] = []
        for m in pool:
            mid = m["id"]
            if mid in excluded or not _is_cooled_down(mid, now):
                continue
            ram_mb = int(m.get("ram_mb") or 2000)
            if ram_mb > hw.max_recommended_model_mb:
                continue
            ok, _ = can_load_local_model(ram_mb)
            if not ok and not m.get("installed"):
                continue
            eligible.append(m)

        if not eligible:
            return {
                "selected_model": "free-cloud-fallback",
                "role": resolved_role,
                "switched": False,
                "installed": False,
                "reason": (
                    "Kein lokales Modell passt aktuell sicher ins RAM-/Hardware-Budget. "
                    "Kostenlose Cloud-Alternative oder kleineres Modell empfohlen."
                ),
                "hw_tier": hw.tier,
                "fallback_cloud": True,
            }

        # Score: role match > installed > smaller RAM when tight
        eligible.sort(
            key=lambda m: (
                resolved_role not in m.get("roles", []),
                not m.get("installed", False),
                int(m.get("ram_mb") or 9999) if hw.tier in ("ultra_low", "low") else -int(m.get("ram_mb") or 0),
            )
        )
        best = eligible[0]
        switched = bool(active and active != best["id"])
        if switched:
            # Release unused memory before switching (single active large model rule).
            release_unused_memory()
            _STATE["switch_count"] += 1
        _STATE["active_model"] = best["id"]
        _STATE["active_role"] = resolved_role
        if task_id:
            _STATE["active_task_id"] = task_id
        _STATE["loaded_at"] = now
        _STATE["history"].append(
            {
                "event": "switch" if switched else "select",
                "from": active or None,
                "to": best["id"],
                "role": resolved_role,
                "task_id": task_id,
                "ts": now,
            }
        )
        _STATE["history"] = _STATE["history"][-100:]
        return {
            "selected_model": best["id"],
            "display_name": best.get("display_name", best["id"]),
            "role": resolved_role,
            "switched": switched,
            "installed": bool(best.get("installed")),
            "reason": f"Bestes passendes Modell für Rolle '{resolved_role}' (Stufe '{hw.tier}').",
            "hw_tier": hw.tier,
            "fallback_cloud": False,
        }


def handoff_task(
    task_id: str,
    to_role: str,
    reason: str,
    summary: str = "",
    to_model: str | None = None,
    exclude_current: bool = False,
) -> dict[str, Any]:
    """Hand off a task from the current model to another model with full shared memory."""
    mem = get_memory(task_id)
    prev_model = mem.get("active_model") or _STATE.get("active_model") or "none"
    exclude = {prev_model} if exclude_current and prev_model != "none" else set()

    if to_model:
        chosen_id = to_model
        release_unused_memory()
        with _LOCK:
            if prev_model and prev_model != chosen_id:
                _STATE["switch_count"] += 1
            _STATE["active_model"] = chosen_id
            _STATE["active_role"] = to_role
            _STATE["active_task_id"] = task_id
            _STATE["loaded_at"] = time.time()
    else:
        selection = select_model(role=to_role, task_id=task_id, exclude=exclude)
        chosen_id = selection["selected_model"]

    updated = record_handoff(
        task_id=task_id,
        from_model=prev_model,
        to_model=chosen_id,
        to_role=to_role,
        reason=reason,
        summary=summary,
    )
    prompt = build_handoff_prompt(task_id)
    return {
        "task_id": task_id,
        "from_model": prev_model,
        "to_model": chosen_id,
        "to_role": to_role,
        "checkpoint_version": updated.get("checkpoint_version"),
        "handoff_prompt": prompt,
    }


def record_model_failure(
    model_id: str,
    error: str,
    task_id: str = "",
    auto_failover: bool = True,
) -> dict[str, Any]:
    """Record a model crash/error, put it on cooldown, and fail over without losing progress."""
    now = time.time()
    event = {
        "model_id": model_id,
        "error": (error or "")[:500],
        "task_id": task_id,
        "ts": now,
    }
    with _LOCK:
        _STATE["failures"].append(event)
        _STATE["failures"] = _STATE["failures"][-50:]
        _STATE["cooldowns"][model_id] = now + _FAILURE_COOLDOWN_S

    release_unused_memory()

    failover: dict[str, Any] | None = None
    if task_id:
        try:
            mem = get_memory(task_id)
            update_memory(task_id, {"errors": [f"Modellabsturz ({model_id}): {event['error']}"]})
            if auto_failover:
                failover = handoff_task(
                    task_id=task_id,
                    to_role=mem.get("active_role") or "coding",
                    reason=f"Automatisches Failover nach Fehler von {model_id}",
                    summary="Arbeitsstand aus Checkpoint erhalten.",
                    exclude_current=True,
                )
        except KeyError:
            pass

    return {
        "recorded": True,
        "cooldown_until": _STATE["cooldowns"][model_id],
        "failover": failover,
    }


def resume_task(task_id: str) -> dict[str, Any]:
    """Resume an interrupted task by selecting a healthy model and rebuilding handoff context."""
    mem = get_memory(task_id)
    role = mem.get("active_role") or infer_role_from_prompt(mem.get("original_goal", ""))
    selection = select_model(role=role, task_id=task_id)
    update_memory(
        task_id,
        {
            "status": "in_progress",
            "active_model": selection["selected_model"],
            "active_role": role,
        },
    )
    return {
        "task_id": task_id,
        "selection": selection,
        "handoff_prompt": build_handoff_prompt(task_id),
        "memory": get_memory(task_id),
    }


def get_orchestrator_state() -> dict[str, Any]:
    with _LOCK:
        return {
            "active_model": _STATE["active_model"],
            "active_role": _STATE["active_role"],
            "active_task_id": _STATE["active_task_id"],
            "switch_count": _STATE["switch_count"],
            "failures": list(_STATE["failures"][-10:]),
            "history": list(_STATE["history"][-20:]),
            "active_cooldowns": {
                k: v for k, v in _STATE["cooldowns"].items() if v > time.time()
            },
        }
