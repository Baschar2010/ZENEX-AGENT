"""FastAPI router exposing unified ZENEX AGENT status, RAM, models, tasks, and dev tools."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from zenex import UPSTREAM_VERSIONS, __version__
from zenex.dev_tools import (
    analyze_project,
    authorize_dir,
    create_task,
    delete_project_file,
    delete_task,
    list_authorized_dirs,
    list_tasks,
    read_project_file,
    run_dev_command,
    update_task,
    write_project_file,
)
from zenex.hardware_detect import detect_hardware
from zenex.hf_manager import (
    detect_local_runtimes,
    download_catalog_model,
    get_download_status,
    list_catalog,
    list_installed_models,
    recommend_models_for_hardware,
    remove_installed_model,
    search_hf_gguf,
)
from zenex.model_health import check_models_health
from zenex.multi_model import (
    get_orchestrator_state,
    handoff_task,
    record_model_failure,
    resume_task,
    select_model,
)
from zenex.ram_guard import measure_memory, release_unused_memory
from zenex.shared_memory import (
    build_handoff_prompt,
    get_memory,
    init_memory,
    list_memories,
    update_memory,
)
from zenex.windows_env import detect_windows_tools

zenex_router = APIRouter(prefix="/v1/zenex", tags=["zenex"])


class AuthorizeDirRequest(BaseModel):
    path: str


class AnalyzeRequest(BaseModel):
    root: str


class ReadFileRequest(BaseModel):
    root: str
    path: str


class WriteFileRequest(BaseModel):
    root: str
    path: str
    content: str


class DeleteFileRequest(BaseModel):
    root: str
    path: str
    confirmed: bool = False


class CommandRequest(BaseModel):
    root: str
    command: str
    shell: str = "powershell"
    timeout: int = Field(default=120, ge=5, le=300)
    confirmed: bool = False


class TaskCreateRequest(BaseModel):
    title: str
    steps: list[str] = Field(default_factory=list)
    project_dir: str = ""


class TaskUpdateRequest(BaseModel):
    title: str | None = None
    status: str | None = None
    steps: list[dict[str, Any]] | None = None
    notes: str | None = None
    project_dir: str | None = None


@zenex_router.get("/status")
def zenex_status() -> dict[str, Any]:
    mem = measure_memory()
    tasks = list_tasks()
    active = [t for t in tasks if t.get("status") in ("pending", "in_progress")]
    return {
        "name": "ZENEX AGENT",
        "version": __version__,
        "upstream": UPSTREAM_VERSIONS,
        "memory": mem.__dict__,
        "windows_tools": detect_windows_tools(),
        "authorized_dirs": list_authorized_dirs(),
        "active_tasks": len(active),
        "total_tasks": len(tasks),
    }


@zenex_router.post("/gc")
def zenex_gc() -> dict[str, Any]:
    return release_unused_memory()


@zenex_router.get("/models/health")
def zenex_models_health() -> dict[str, Any]:
    return check_models_health(probe_local=True)


@zenex_router.get("/tasks")
def zenex_list_tasks() -> list[dict[str, Any]]:
    return list_tasks()


@zenex_router.post("/tasks")
def zenex_create_task(body: TaskCreateRequest) -> dict[str, Any]:
    if not body.title.strip():
        raise HTTPException(status_code=400, detail="Titel erforderlich")
    return create_task(body.title, body.steps, body.project_dir)


@zenex_router.patch("/tasks/{task_id}")
def zenex_update_task(task_id: str, body: TaskUpdateRequest) -> dict[str, Any]:
    try:
        return update_task(task_id, body.model_dump(exclude_none=True))
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@zenex_router.delete("/tasks/{task_id}")
def zenex_delete_task(task_id: str) -> dict[str, bool]:
    if not delete_task(task_id):
        raise HTTPException(status_code=404, detail="Aufgabe nicht gefunden")
    return {"deleted": True}


@zenex_router.get("/dev/authorized")
def zenex_get_authorized() -> list[str]:
    return list_authorized_dirs()


@zenex_router.post("/dev/authorize")
def zenex_authorize(body: AuthorizeDirRequest) -> dict[str, str]:
    try:
        return {"path": authorize_dir(body.path)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@zenex_router.post("/dev/analyze")
def zenex_analyze(body: AnalyzeRequest) -> dict[str, Any]:
    try:
        return analyze_project(body.root)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@zenex_router.post("/dev/read")
def zenex_read(body: ReadFileRequest) -> dict[str, Any]:
    try:
        return read_project_file(body.root, body.path)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@zenex_router.post("/dev/write")
def zenex_write(body: WriteFileRequest) -> dict[str, Any]:
    try:
        return write_project_file(body.root, body.path, body.content)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@zenex_router.post("/dev/delete")
def zenex_delete(body: DeleteFileRequest) -> dict[str, Any]:
    try:
        return delete_project_file(body.root, body.path, confirmed=body.confirmed)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@zenex_router.post("/dev/command")
def zenex_command(body: CommandRequest) -> dict[str, Any]:
    try:
        return run_dev_command(
            body.root,
            body.command,
            shell=body.shell,
            timeout=body.timeout,
            confirmed=body.confirmed,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


# -- Hardware, Hugging Face GGUF & Local Runtime endpoints --------------------------


class DownloadRequest(BaseModel):
    model_id: str
    background: bool = True


class MemoryInitRequest(BaseModel):
    task_id: str
    original_goal: str
    project_dir: str = ""
    open_tasks: list[str] = Field(default_factory=list)


class SelectModelRequest(BaseModel):
    role: str | None = None
    prompt: str = ""
    task_id: str = ""


class HandoffRequest(BaseModel):
    task_id: str
    to_role: str
    reason: str
    summary: str = ""
    to_model: str | None = None


class FailureRequest(BaseModel):
    model_id: str
    error: str
    task_id: str = ""
    auto_failover: bool = True


@zenex_router.get("/hardware")
def zenex_hardware(force: bool = False) -> dict[str, Any]:
    return recommend_models_for_hardware(detect_hardware(force=force))


@zenex_router.get("/runtime")
def zenex_runtime() -> dict[str, Any]:
    return detect_local_runtimes()


@zenex_router.get("/hf/catalog")
def zenex_hf_catalog(compatible_only: bool = False) -> list[dict[str, Any]]:
    return list_catalog(include_incompatible=not compatible_only)


@zenex_router.get("/hf/search")
def zenex_hf_search(q: str, limit: int = 12) -> list[dict[str, Any]]:
    try:
        return search_hf_gguf(q, limit=limit)
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@zenex_router.get("/hf/models")
def zenex_hf_models() -> dict[str, Any]:
    return {
        "installed": list_installed_models(),
        "downloads": get_download_status(),
    }


@zenex_router.post("/hf/download")
def zenex_hf_download(body: DownloadRequest) -> dict[str, Any]:
    try:
        return download_catalog_model(body.model_id, background=body.background)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@zenex_router.delete("/hf/models/{model_id}")
def zenex_hf_delete(model_id: str) -> dict[str, bool]:
    if not remove_installed_model(model_id):
        raise HTTPException(status_code=404, detail="Modell nicht installiert")
    return {"deleted": True}


# -- Shared Persistent Task Memory --------------------------------------------------


@zenex_router.get("/memory")
def zenex_list_memories() -> list[dict[str, Any]]:
    return list_memories()


@zenex_router.post("/memory")
def zenex_init_memory(body: MemoryInitRequest) -> dict[str, Any]:
    return init_memory(body.task_id, body.original_goal, body.project_dir, body.open_tasks)


@zenex_router.get("/memory/{task_id}")
def zenex_get_memory(task_id: str) -> dict[str, Any]:
    try:
        return {
            "memory": get_memory(task_id),
            "handoff_prompt": build_handoff_prompt(task_id),
        }
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@zenex_router.patch("/memory/{task_id}")
def zenex_patch_memory(task_id: str, patch: dict[str, Any]) -> dict[str, Any]:
    return update_memory(task_id, patch)


# -- Multi-Model Orchestrator -------------------------------------------------------


@zenex_router.get("/orchestrator/state")
def zenex_orch_state() -> dict[str, Any]:
    return {
        "orchestrator": get_orchestrator_state(),
        "memory": measure_memory().__dict__,
        "runtimes": detect_local_runtimes(),
    }


@zenex_router.post("/orchestrator/select")
def zenex_orch_select(body: SelectModelRequest) -> dict[str, Any]:
    return select_model(role=body.role, prompt=body.prompt, task_id=body.task_id)


@zenex_router.post("/orchestrator/handoff")
def zenex_orch_handoff(body: HandoffRequest) -> dict[str, Any]:
    try:
        return handoff_task(
            body.task_id,
            to_role=body.to_role,
            reason=body.reason,
            summary=body.summary,
            to_model=body.to_model,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@zenex_router.post("/orchestrator/failure")
def zenex_orch_failure(body: FailureRequest) -> dict[str, Any]:
    return record_model_failure(
        body.model_id,
        body.error,
        task_id=body.task_id,
        auto_failover=body.auto_failover,
    )


@zenex_router.post("/orchestrator/resume/{task_id}")
def zenex_orch_resume(task_id: str) -> dict[str, Any]:
    try:
        return resume_task(task_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
