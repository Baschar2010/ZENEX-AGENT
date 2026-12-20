"""Hugging Face Hub integration for free, license-checked local GGUF models.

Uses httpx directly against the official Hugging Face REST API so no heavy
extra libraries are required. Enforces RAM and disk checks before downloading
and reuses already installed model files.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import threading
import time
from pathlib import Path
from typing import Any

import httpx

from ultron.core.paths import get_config_dir
from zenex.hardware_detect import HardwareProfile, detect_hardware
from zenex.ram_guard import can_load_local_model

HF_API = "https://huggingface.co/api/models"

# Known open-source licenses considered safe for local free usage.
PERMISSIVE_LICENSES = frozenset(
    {
        "apache-2.0",
        "mit",
        "bsd-2-clause",
        "bsd-3-clause",
        "cc-by-4.0",
        "mpl-2.0",
        "isc",
        "unlicense",
        "gemma",
        "qwen",
        "qwen-research",
        "llama3",
        "llama3.1",
        "llama3.2",
        "llama3.3",
        "other",
    }
)

# Curated, free, license-checked starter catalog tailored for each hardware tier.
# Every entry points to real, public, non-gated Hugging Face GGUF repositories.
CURATED_CATALOG: list[dict[str, Any]] = [
    {
        "id": "qwen2.5-0.5b-instruct-q4_k_m",
        "repo_id": "Qwen/Qwen2.5-0.5B-Instruct-GGUF",
        "filename": "qwen2.5-0.5b-instruct-q4_k_m.gguf",
        "display_name": "Qwen 2.5 0.5B Instruct (Q4_K_M)",
        "license": "apache-2.0",
        "params_b": 0.5,
        "disk_mb": 491,
        "ram_mb": 900,
        "roles": ["fast_chat", "planning", "review"],
        "min_tier": "ultra_low",
        "notes": "Extrem sparsam, ideal für schwache PCs und schnelle Status-/Planungsaufgaben.",
    },
    {
        "id": "qwen2.5-coder-1.5b-instruct-q4_k_m",
        "repo_id": "Qwen/Qwen2.5-Coder-1.5B-Instruct-GGUF",
        "filename": "qwen2.5-coder-1.5b-instruct-q4_k_m.gguf",
        "display_name": "Qwen 2.5 Coder 1.5B Instruct (Q4_K_M)",
        "license": "apache-2.0",
        "params_b": 1.5,
        "disk_mb": 1120,
        "ram_mb": 1650,
        "roles": ["coding", "testing", "web", "android"],
        "min_tier": "low",
        "notes": "Starkes kompaktes Programmiermodell für Windows/CPU/16-GB-RAM.",
    },
    {
        "id": "qwen2.5-3b-instruct-q4_k_m",
        "repo_id": "Qwen/Qwen2.5-3B-Instruct-GGUF",
        "filename": "qwen2.5-3b-instruct-q4_k_m.gguf",
        "display_name": "Qwen 2.5 3B Instruct (Q4_K_M)",
        "license": "qwen-research",
        "params_b": 3.0,
        "disk_mb": 2100,
        "ram_mb": 2900,
        "roles": ["planning", "review", "fast_chat"],
        "min_tier": "mid",
        "notes": "Ausgewogenes deutsches/mehrsprachiges Planungs- und Prüfmodell für 16-GB-PCs.",
    },
    {
        "id": "qwen2.5-coder-3b-instruct-q4_k_m",
        "repo_id": "Qwen/Qwen2.5-Coder-3B-Instruct-GGUF",
        "filename": "qwen2.5-coder-3b-instruct-q4_k_m.gguf",
        "display_name": "Qwen 2.5 Coder 3B Instruct (Q4_K_M)",
        "license": "qwen-research",
        "params_b": 3.0,
        "disk_mb": 2100,
        "ram_mb": 2950,
        "roles": ["coding", "testing", "android", "web"],
        "min_tier": "mid",
        "notes": "Empfohlenes Haupt-Programmiermodell für Ryzen 5 7530U / 16 GB RAM (≤ 8 GB Gesamt-RAM).",
    },
    {
        "id": "llama-3.2-3b-instruct-q4_k_m",
        "repo_id": "bartowski/Llama-3.2-3B-Instruct-GGUF",
        "filename": "Llama-3.2-3B-Instruct-Q4_K_M.gguf",
        "display_name": "Llama 3.2 3B Instruct (Q4_K_M)",
        "license": "llama3.2",
        "params_b": 3.2,
        "disk_mb": 2020,
        "ram_mb": 2850,
        "roles": ["planning", "review", "fast_chat"],
        "min_tier": "mid",
        "notes": "Gute Alternative für Aufgabenplanung, Zusammenfassung und Fehleranalyse.",
    },
    {
        "id": "qwen2.5-coder-7b-instruct-q4_k_m",
        "repo_id": "Qwen/Qwen2.5-Coder-7B-Instruct-GGUF",
        "filename": "qwen2.5-coder-7b-instruct-q4_k_m.gguf",
        "display_name": "Qwen 2.5 Coder 7B Instruct (Q4_K_M)",
        "license": "apache-2.0",
        "params_b": 7.0,
        "disk_mb": 4680,
        "ram_mb": 5600,
        "roles": ["coding", "android", "web", "review", "planning"],
        "min_tier": "high",
        "notes": "Für leistungsstarke PCs (≥ 24 GB RAM oder dedizierte GPU ≥ 6–8 GB VRAM).",
    },
]

_TIER_ORDER = {"ultra_low": 0, "low": 1, "mid": 2, "high": 3}
_LOCK = threading.Lock()
_DOWNLOADS: dict[str, dict[str, Any]] = {}


def _state_dir() -> Path:
    override = os.environ.get("ZENEX_STATE_DIR")
    return Path(override) if override else get_config_dir()


def get_models_dir() -> Path:
    override = os.environ.get("ZENEX_MODELS_DIR")
    d = Path(override) if override else (_state_dir() / "models" / "gguf")
    d.mkdir(parents=True, exist_ok=True)
    return d


def _registry_file() -> Path:
    return _state_dir() / "zenex_installed_models.json"


def _load_registry() -> list[dict[str, Any]]:
    try:
        return json.loads(_registry_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def _save_registry(items: list[dict[str, Any]]) -> None:
    path = _registry_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(items, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def check_license_status(license_tag: str | None) -> dict[str, Any]:
    raw = (license_tag or "").strip().lower()
    if not raw:
        return {"license": "unknown", "allowed": False, "warning": "Lizenz unbekannt — vor Nutzung prüfen."}
    if raw in PERMISSIVE_LICENSES:
        return {"license": raw, "allowed": True, "warning": ""}
    if any(k in raw for k in ("apache", "mit", "bsd", "cc-by")):
        return {"license": raw, "allowed": True, "warning": ""}
    return {
        "license": raw,
        "allowed": False,
        "warning": f"Lizenz '{raw}' ist nicht auf der Standard-Freigabeliste — manuelle Prüfung empfohlen.",
    }


def evaluate_model_fit(model: dict[str, Any], hw: HardwareProfile | None = None) -> dict[str, Any]:
    hw = hw or detect_hardware()
    ram_mb = float(model.get("ram_mb") or 2000)
    disk_mb = float(model.get("disk_mb") or 1500)
    lic = check_license_status(model.get("license"))

    reasons: list[str] = []
    compatible = True
    if ram_mb > hw.max_recommended_model_mb:
        compatible = False
        reasons.append(f"RAM-Bedarf (~{ram_mb:.0f} MB) > empfohlenes Limit ({hw.max_recommended_model_mb} MB) für Stufe '{hw.tier}'.")
    if disk_mb / 1024 > max(0.0, hw.disk_free_gb - 1.0):
        compatible = False
        reasons.append(f"Nicht genug freier Speicherplatz ({hw.disk_free_gb:.1f} GB frei, benötigt ~{disk_mb / 1024:.1f} GB + 1 GB Puffer).")
    if not lic["allowed"]:
        reasons.append(lic["warning"])

    return {
        "compatible": compatible,
        "license_ok": lic["allowed"],
        "reasons": reasons,
        "hw_tier": hw.tier,
    }


def list_catalog(include_incompatible: bool = True, hw: HardwareProfile | None = None) -> list[dict[str, Any]]:
    hw = hw or detect_hardware()
    installed_ids = {m["id"] for m in list_installed_models()}
    items: list[dict[str, Any]] = []
    for entry in CURATED_CATALOG:
        fit = evaluate_model_fit(entry, hw)
        if not include_incompatible and not fit["compatible"]:
            continue
        items.append(
            {
                **entry,
                "installed": entry["id"] in installed_ids,
                "fit": fit,
            }
        )
    items.sort(key=lambda m: (not m["fit"]["compatible"], -_TIER_ORDER.get(m["min_tier"], 0)))
    return items


def recommend_models_for_hardware(hw: HardwareProfile | None = None) -> dict[str, Any]:
    hw = hw or detect_hardware()
    compatible = [m for m in list_catalog(include_incompatible=False, hw=hw)]
    by_role: dict[str, dict[str, Any]] = {}
    for role in ("planning", "coding", "testing", "review", "fast_chat", "android", "web"):
        candidates = [m for m in compatible if role in m.get("roles", [])]
        if candidates:
            # Prefer highest fitting tier, then smallest disk footprint on ties
            candidates.sort(key=lambda m: (-_TIER_ORDER.get(m["min_tier"], 0), m["disk_mb"]))
            by_role[role] = candidates[0]
    return {
        "hardware": hw.__dict__,
        "recommended_by_role": by_role,
        "compatible_count": len(compatible),
        "fallback_to_free_cloud": len(compatible) == 0,
    }


def list_installed_models() -> list[dict[str, Any]]:
    items = _load_registry()
    valid: list[dict[str, Any]] = []
    for item in items:
        p = Path(item.get("local_path", ""))
        if p.is_file():
            item["exists"] = True
            item["actual_size_mb"] = round(p.stat().st_size / (1024 * 1024), 1)
            valid.append(item)
    return valid


def register_existing_gguf(
    file_path: str,
    model_id: str,
    display_name: str | None = None,
    license_name: str = "unknown",
    roles: list[str] | None = None,
    ram_mb: int | None = None,
    repo_id: str = "local",
) -> dict[str, Any]:
    p = Path(file_path).resolve()
    if not p.is_file():
        raise FileNotFoundError(f"GGUF-Datei nicht gefunden: {p}")
    size_mb = round(p.stat().st_size / (1024 * 1024), 1)
    est_ram = ram_mb or int(max(500, size_mb * 1.35))
    entry = {
        "id": model_id,
        "repo_id": repo_id,
        "filename": p.name,
        "display_name": display_name or p.stem,
        "local_path": str(p),
        "license": license_name,
        "disk_mb": size_mb,
        "ram_mb": est_ram,
        "roles": roles or ["fast_chat", "coding"],
        "installed_at": time.time(),
    }
    with _LOCK:
        items = [x for x in _load_registry() if x.get("id") != model_id]
        items.append(entry)
        _save_registry(items)
    return entry


def remove_installed_model(model_id: str) -> bool:
    with _LOCK:
        items = _load_registry()
        target = next((x for x in items if x.get("id") == model_id), None)
        if not target:
            return False
        p = Path(target.get("local_path", ""))
        models_root = get_models_dir().resolve()
        if p.is_file() and p.resolve().is_relative_to(models_root):
            try:
                p.unlink()
            except OSError:
                pass
        _save_registry([x for x in items if x.get("id") != model_id])
    return True


def search_hf_gguf(query: str, limit: int = 12) -> list[dict[str, Any]]:
    """Query the official Hugging Face API for free, non-gated GGUF models."""
    limit = max(1, min(int(limit), 30))
    params = {
        "search": f"{query.strip()} gguf".strip(),
        "sort": "downloads",
        "direction": "-1",
        "limit": str(limit),
    }
    try:
        r = httpx.get(HF_API, params=params, timeout=10.0)
        r.raise_for_status()
        data = r.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise RuntimeError(f"Hugging-Face-Suche fehlgeschlagen: {exc}") from exc

    results: list[dict[str, Any]] = []
    for item in data:
        if item.get("gated"):
            continue  # skip gated/approval/paid repos
        tags = item.get("tags") or []
        lic_tag = next((t.split(":", 1)[1] for t in tags if t.startswith("license:")), "")
        lic_info = check_license_status(lic_tag)
        results.append(
            {
                "repo_id": item.get("id", ""),
                "downloads": item.get("downloads", 0),
                "likes": item.get("likes", 0),
                "license": lic_info["license"],
                "license_ok": lic_info["allowed"],
                "license_warning": lic_info["warning"],
                "is_gguf": "gguf" in tags or "gguf" in str(item.get("id", "")).lower(),
                "url": f"https://huggingface.co/{item.get('id', '')}",
            }
        )
    return [r for r in results if r["is_gguf"]]


def get_download_status(model_id: str | None = None) -> dict[str, Any]:
    with _LOCK:
        if model_id:
            return dict(_DOWNLOADS.get(model_id, {"id": model_id, "state": "idle"}))
        return {k: dict(v) for k, v in _DOWNLOADS.items()}


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def download_catalog_model(model_id: str, background: bool = False) -> dict[str, Any]:
    """Download a curated GGUF model with safety checks, resume, and reuse."""
    entry = next((m for m in CURATED_CATALOG if m["id"] == model_id), None)
    if not entry:
        raise ValueError(f"Unbekanntes Katalog-Modell: {model_id}")

    # Reuse if already downloaded
    dest = get_models_dir() / entry["filename"]
    if dest.is_file() and dest.stat().st_size > 1024 * 1024:
        existing = register_existing_gguf(
            str(dest),
            model_id=entry["id"],
            display_name=entry["display_name"],
            license_name=entry["license"],
            roles=entry["roles"],
            ram_mb=entry["ram_mb"],
            repo_id=entry["repo_id"],
        )
        return {"id": model_id, "state": "already_installed", "model": existing}

    hw = detect_hardware()
    fit = evaluate_model_fit(entry, hw)
    if not fit["compatible"]:
        raise RuntimeError("Modell für diese Hardware nicht geeignet: " + "; ".join(fit["reasons"]))
    ram_ok, ram_reason = can_load_local_model(int(entry["ram_mb"]))
    if not ram_ok:
        raise RuntimeError(ram_reason)

    url = f"https://huggingface.co/{entry['repo_id']}/resolve/main/{entry['filename']}"

    def _run() -> dict[str, Any]:
        part = dest.with_suffix(dest.suffix + ".part")
        with _LOCK:
            _DOWNLOADS[model_id] = {
                "id": model_id,
                "state": "downloading",
                "downloaded_mb": 0.0,
                "total_mb": float(entry["disk_mb"]),
                "progress_pct": 0.0,
                "error": "",
                "started_at": time.time(),
            }
        try:
            existing_bytes = part.stat().st_size if part.is_file() else 0
            headers = {"Range": f"bytes={existing_bytes}-"} if existing_bytes > 0 else {}
            with httpx.stream("GET", url, headers=headers, follow_redirects=True, timeout=60.0) as resp:
                if resp.status_code not in (200, 206):
                    raise RuntimeError(f"Hugging Face HTTP {resp.status_code}")
                total = int(resp.headers.get("content-length", 0)) + (existing_bytes if resp.status_code == 206 else 0)
                mode = "ab" if resp.status_code == 206 else "wb"
                written = existing_bytes if resp.status_code == 206 else 0
                with part.open(mode) as fh:
                    for chunk in resp.iter_bytes(chunk_size=1024 * 1024):
                        fh.write(chunk)
                        written += len(chunk)
                        pct = round((written / total) * 100, 1) if total > 0 else 0.0
                        with _LOCK:
                            _DOWNLOADS[model_id].update(
                                downloaded_mb=round(written / (1024 * 1024), 1),
                                total_mb=round(total / (1024 * 1024), 1) if total else float(entry["disk_mb"]),
                                progress_pct=pct,
                            )
            part.replace(dest)
            installed = register_existing_gguf(
                str(dest),
                model_id=entry["id"],
                display_name=entry["display_name"],
                license_name=entry["license"],
                roles=entry["roles"],
                ram_mb=entry["ram_mb"],
                repo_id=entry["repo_id"],
            )
            installed["sha256"] = _sha256_file(dest)
            with _LOCK:
                _DOWNLOADS[model_id].update(state="completed", progress_pct=100.0, finished_at=time.time())
            return {"id": model_id, "state": "completed", "model": installed}
        except Exception as exc:
            with _LOCK:
                _DOWNLOADS[model_id].update(state="failed", error=str(exc), finished_at=time.time())
            raise

    if background:
        t = threading.Thread(target=lambda: _safe_run(_run), name=f"hf-dl-{model_id}", daemon=True)
        t.start()
        return {"id": model_id, "state": "started"}
    return _run()


def _safe_run(fn: Any) -> None:
    try:
        fn()
    except Exception:
        pass


def detect_local_runtimes() -> dict[str, Any]:
    """Detect compatible local GGUF inference runtimes."""
    ollama_path = shutil.which("ollama")
    llama_server = shutil.which("llama-server") or shutil.which("llama-cli")
    return {
        "ollama": {"available": bool(ollama_path), "path": ollama_path},
        "llama_cpp": {"available": bool(llama_server), "path": llama_server},
        "models_dir": str(get_models_dir()),
        "installed_gguf_count": len(list_installed_models()),
    }
