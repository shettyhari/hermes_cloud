from fastapi import APIRouter, Depends, HTTPException, Query

from app.core.security import get_current_user, require_roles
from app.models.models import User
from app.schemas.schemas import MemoryFileWriteRequest
from app.api.routes_agents import agent_adapter
from app.services.hermes_adapter import HermesAdapter, HermesAdapterError

router = APIRouter(prefix="/api/memory", tags=["memory"])


@router.get("/files")
async def list_memory_files(_: User = Depends(get_current_user), adapter: HermesAdapter = Depends(agent_adapter)):
    hermes = adapter
    return {
        "files": hermes.list_memory_files(),
        "read_only_notice": "Allowlisted .md memory files are editable by Admins; state.db and .env remain protected.",
    }


@router.get("/file")
async def read_memory_file(
    path: str = Query(..., min_length=1),
    _: User = Depends(get_current_user),
    adapter: HermesAdapter = Depends(agent_adapter),
):
    hermes = adapter
    try:
        content = hermes.read_memory_file(path)
        return {"path": path, "content": content}
    except HermesAdapterError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.put("/file")
async def write_memory_file(
    payload: MemoryFileWriteRequest,
    _: User = Depends(require_roles("super_admin", "admin")),
    adapter: HermesAdapter = Depends(agent_adapter),
):
    hermes = adapter
    try:
        return hermes.write_memory_file(payload.path, payload.content)
    except HermesAdapterError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.delete("/file")
async def delete_memory_file(
    path: str = Query(..., min_length=1),
    _: User = Depends(require_roles("super_admin", "admin")),
    adapter: HermesAdapter = Depends(agent_adapter),
):
    hermes = adapter
    try:
        return hermes.delete_memory_file(path)
    except HermesAdapterError as exc:
        status_code = 404 if "not found" in str(exc).lower() else 400
        raise HTTPException(status_code=status_code, detail=str(exc))


@router.get("/search")
async def search_memory(
    q: str = Query(..., min_length=1),
    _: User = Depends(get_current_user),
    adapter: HermesAdapter = Depends(agent_adapter),
):
    hermes = adapter
    return {"query": q, "matches": hermes.search_memory(q)}
