"""Free-tier & local model provider health check with honest rate-limit docs.

Never exposes API key values. Uses OpenJarvis's ``normalize_ollama_host`` so
addresses without an ``http://`` scheme work reliably on Windows.
"""

from __future__ import annotations

import os
from typing import Any

import httpx

from ultron.core.ollama_host import ollama_host_from_env
from ultron.server.cloud_router import _load_keys
from zenex.ram_guard import can_load_local_model

# Actual known free-tier constraints (no false "unlimited" claims).
PROVIDER_CATALOG: list[dict[str, Any]] = [
    {
        "id": "nvidia",
        "name": "NVIDIA NIM (Free Tier)",
        "env_key": "NVIDIA_API_KEY",
        "base_url": "https://integrate.api.nvidia.com/v1",
        "default_model": "nvidia/nemotron-3.5-lightning-30b-a3b",
        "cost": "$0 (kostenloses Kontingent)",
        "limits": "Raten- und Credit-Limits gemäß build.nvidia.com; Konto ohne Kreditkarte.",
    },
    {
        "id": "openrouter",
        "name": "OpenRouter (:free Modelle)",
        "env_key": "OPENROUTER_API_KEY",
        "base_url": "https://openrouter.ai/api/v1",
        "default_model": "nvidia/nemotron-3.5-lightning:free",
        "cost": "$0 für ':free' Modelle",
        "limits": "Tägliche/minütliche Ratenlimits je nach Konto; Modelle können wechseln.",
    },
    {
        "id": "gemini",
        "name": "Google Gemini API (Free Tier)",
        "env_key": "GEMINI_API_KEY",
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
        "default_model": "gemini-2.5-flash",
        "cost": "$0 im Free Tier",
        "limits": "RPM/TPM/Tageslimits je nach Modell; Free-Tier-Nutzung gemäß Google-Bedingungen.",
    },
    {
        "id": "omniroute",
        "name": "OmniRoute (lokaler Free-Router)",
        "env_key": "OMNIROUTE_API_KEY",
        "base_url": os.environ.get("OMNIROUTE_URL", "http://127.0.0.1:20128"),
        "default_model": "ultron-free",
        "cost": "$0 (lokaler Router)",
        "limits": "Übernimmt automatischen Anbieter-Failover zwischen konfigurierten Free-Modellen.",
    },
]


def _check_http(url: str, timeout: float = 1.5) -> tuple[bool, str]:
    try:
        resp = httpx.get(url, timeout=timeout)
        return resp.status_code < 500, f"HTTP {resp.status_code}"
    except httpx.HTTPError as exc:
        return False, type(exc).__name__


def check_models_health(probe_local: bool = True) -> dict[str, Any]:
    """Return provider configuration, reachability, RAM safety, and honest limits."""
    keys = _load_keys()
    providers: list[dict[str, Any]] = []

    for entry in PROVIDER_CATALOG:
        env_key = entry["env_key"]
        has_key = bool(os.environ.get(env_key) or keys.get(env_key))
        reachable: bool | None = None
        note = "API-Key fehlt (optional)" if not has_key else "API-Key gesetzt"

        if entry["id"] == "omniroute":
            base = entry["base_url"].rstrip("/")
            ok, msg = _check_http(f"{base}/v1/models", timeout=1.0)
            reachable = ok
            note = f"Erreichbar ({msg})" if ok else f"Nicht gestartet ({msg})"
            configured = ok
        else:
            configured = has_key

        providers.append(
            {
                "id": entry["id"],
                "name": entry["name"],
                "configured": configured,
                "reachable": reachable,
                "default_model": entry["default_model"],
                "cost": entry["cost"],
                "limits": entry["limits"],
                "note": note,
            }
        )

    ollama_url = ollama_host_from_env()
    ollama_models: list[str] = []
    ollama_ok = False
    if probe_local:
        try:
            r = httpx.get(f"{ollama_url}/api/tags", timeout=1.2)
            if r.status_code == 200:
                ollama_ok = True
                data = r.json()
                ollama_models = [m.get("name", "") for m in data.get("models", []) if m.get("name")]
        except (httpx.HTTPError, ValueError):
            ollama_ok = False

    ram_ok, ram_reason = can_load_local_model(2200)
    recommended = next((p["id"] for p in providers if p["configured"]), "ollama" if (ollama_ok and ram_ok) else "none")

    return {
        "recommended_provider": recommended,
        "providers": providers,
        "local_ollama": {
            "url": ollama_url,
            "reachable": ollama_ok,
            "models": ollama_models,
            "safe_to_load_2b": ram_ok,
            "ram_check": ram_reason,
            "cost": "$0 (lokal auf deinem PC)",
            "limits": "Begrenzt durch 16 GB RAM / AMD CPU ohne NVIDIA-GPU.",
        },
        "no_paid_key_required": True,
    }
