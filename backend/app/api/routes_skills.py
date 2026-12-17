from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import get_current_user, require_roles
from app.models.models import ToolExecution, User
from app.schemas.schemas import SkillCreateRequest, SkillUpdateRequest
from app.api.routes_agents import agent_adapter
from app.services.hermes_adapter import HermesAdapter, HermesAdapterError

router = APIRouter(prefix="/api/skills", tags=["skills"])


def _skill_http_error(exc: HermesAdapterError) -> HTTPException:
    msg = str(exc)
    lower = msg.lower()
    if "not found" in lower:
        code = status.HTTP_404_NOT_FOUND
    elif "already exists" in lower:
        code = status.HTTP_409_CONFLICT
    else:
        code = status.HTTP_400_BAD_REQUEST
    return HTTPException(status_code=code, detail=msg)


@router.get("")
async def list_skills_and_tools(_: User = Depends(get_current_user), adapter: HermesAdapter = Depends(agent_adapter)):
    hermes = adapter
    skills = hermes.list_skills()
    health = await hermes.health_check()
    return {
        "skills": skills,
        "runtime_status": health["status"],
        "native_tools": [
            {"name": "terminal", "description": "Sandboxed Hermes command execution", "permission": "hermes-runtime"},
            {"name": "file_ops", "description": "Workspace file read/write inside Hermes sandbox", "permission": "hermes-runtime"},
            {"name": "web_search", "description": "Web search & page inspection", "permission": "hermes-runtime"},
            {"name": "memory", "description": "Persistent MEMORY.md & USER.md management", "permission": "hermes-runtime"},
        ],
    }


@router.get("/executions")
async def list_tool_executions(
    limit: int = Query(default=50, ge=1, le=200),
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(select(ToolExecution).order_by(ToolExecution.created_at.desc()).limit(limit))
    rows = res.scalars().all()
    return [
        {
            "id": str(r.id),
            "conversation_id": str(r.conversation_id) if r.conversation_id else None,
            "tool_name": r.tool_name,
            "skill_name": r.skill_name,
            "status": r.status,
            "duration_ms": r.duration_ms,
            "error_message": r.error_message,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@router.get("/{name}")
async def read_skill(
    name: str,
    _: User = Depends(get_current_user),
    adapter: HermesAdapter = Depends(agent_adapter),
):
    hermes = adapter
    try:
        return hermes.read_skill(name)
    except HermesAdapterError as exc:
        raise _skill_http_error(exc)


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_skill(
    payload: SkillCreateRequest,
    _: User = Depends(require_roles("super_admin", "admin")),
    adapter: HermesAdapter = Depends(agent_adapter),
):
    hermes = adapter
    try:
        return hermes.create_skill(payload.name, payload.content)
    except HermesAdapterError as exc:
        raise _skill_http_error(exc)


@router.put("/{name}")
async def update_skill(
    name: str,
    payload: SkillUpdateRequest,
    _: User = Depends(require_roles("super_admin", "admin")),
    adapter: HermesAdapter = Depends(agent_adapter),
):
    hermes = adapter
    try:
        return hermes.update_skill(name, payload.content)
    except HermesAdapterError as exc:
        raise _skill_http_error(exc)


@router.patch("/{name}/toggle")
async def toggle_skill(
    name: str,
    _: User = Depends(require_roles("super_admin", "admin")),
    adapter: HermesAdapter = Depends(agent_adapter),
):
    hermes = adapter
    try:
        return hermes.toggle_skill(name)
    except HermesAdapterError as exc:
        raise _skill_http_error(exc)


@router.delete("/{name}")
async def delete_skill(
    name: str,
    _: User = Depends(require_roles("super_admin", "admin")),
    adapter: HermesAdapter = Depends(agent_adapter),
):
    hermes = adapter
    try:
        return hermes.delete_skill(name)
    except HermesAdapterError as exc:
        raise _skill_http_error(exc)
