from datetime import datetime, timezone
from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import get_current_user, require_roles
from app.models.models import Agent, AgentActivityLog, AgentSetting, AgentSession, User
from app.schemas.schemas import AgentSettingsUpdate
from app.services.hermes_adapter import HermesAdapter, HermesAdapterError

router = APIRouter(prefix="/api/agent", tags=["agent"])


@router.get("/status")
async def get_agent_status(
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(select(Agent).where(Agent.name == "hermes-primary"))
    agent = res.scalar_one_or_none()
    if not agent:
        raise HTTPException(status_code=404, detail="Primary Hermes agent not registered")

    hermes = HermesAdapter()
    health = await hermes.health_check()
    container = hermes.get_container_info()
    models = await hermes.list_models()
    skills = hermes.list_skills()

    agent.status = health["status"]
    agent.last_health_check_at = datetime.now(timezone.utc)
    if container.get("image"):
        agent.runtime_version = container["image"]
    await db.commit()

    settings_res = await db.execute(select(AgentSetting).where(AgentSetting.agent_id == agent.id))
    agent_settings = {s.setting_key: s.setting_value for s in settings_res.scalars().all() if not s.is_sensitive}

    sess_res = await db.execute(
        select(AgentSession).where(AgentSession.is_active.is_(True)).order_by(AgentSession.last_activity_at.desc()).limit(10)
    )
    active_sessions = [
        {
            "id": str(s.id),
            "session_key": s.hermes_session_key,
            "last_activity_at": s.last_activity_at.isoformat(),
        }
        for s in sess_res.scalars().all()
    ]

    return {
        "agent": {
            "id": str(agent.id),
            "name": agent.name,
            "runtime_type": agent.runtime_type,
            "runtime_version": agent.runtime_version or "hermes-agent:latest",
            "status": health["status"],
            "active_model": agent.active_model,
            "endpoint_url": agent.endpoint_url,
            "last_health_check_at": agent.last_health_check_at,
        },
        "health": health,
        "container": container,
        "available_models": [m.get("id") for m in models],
        "skills_count": len(skills),
        "settings": agent_settings,
        "active_sessions": active_sessions,
    }


@router.post("/control/{action}")
async def control_agent(
    action: str,
    actor: User = Depends(require_roles("super_admin", "admin")),
    db: AsyncSession = Depends(get_db),
):
    hermes = HermesAdapter()
    try:
        result = hermes.control_container(action)
    except HermesAdapterError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    res = await db.execute(select(Agent).where(Agent.name == "hermes-primary"))
    agent = res.scalar_one_or_none()
    if agent:
        agent.status = "online" if action in ("start", "restart") else "offline"
        db.add(
            AgentActivityLog(
                agent_id=agent.id,
                user_id=actor.id,
                event_type=f"agent_{action}",
                severity="info",
                message=f"Admin {actor.email} executed '{action}' on {agent.name}",
                details=result,
            )
        )
        await db.commit()
    return result


@router.get("/logs")
async def get_agent_logs(
    tail: int = Query(default=150, ge=10, le=1000),
    _: User = Depends(require_roles("super_admin", "admin")),
):
    hermes = HermesAdapter()
    return {"logs": hermes.get_container_logs(tail=tail)}


@router.put("/settings")
async def update_agent_settings(
    payload: AgentSettingsUpdate,
    actor: User = Depends(require_roles("super_admin", "admin")),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(select(Agent).where(Agent.name == "hermes-primary"))
    agent = res.scalar_one_or_none()
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")

    config_synced = False
    if payload.active_model:
        agent.active_model = payload.active_model
        hermes = HermesAdapter()
        try:
            config_synced = hermes.sync_config_model(payload.active_model)
        except HermesAdapterError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    for k, v in payload.settings.items():
        s_res = await db.execute(
            select(AgentSetting).where(AgentSetting.agent_id == agent.id, AgentSetting.setting_key == k)
        )
        existing = s_res.scalar_one_or_none()
        if existing:
            existing.setting_value = v
            existing.updated_by = actor.id
        else:
            db.add(
                AgentSetting(
                    agent_id=agent.id,
                    setting_key=k,
                    setting_value=v,
                    is_sensitive=False,
                    updated_by=actor.id,
                )
            )

    db.add(
        AgentActivityLog(
            agent_id=agent.id,
            user_id=actor.id,
            event_type="agent_settings_updated",
            severity="info",
            message=f"Updated agent settings (model={agent.active_model})",
        )
    )
    await db.commit()
    return {"status": "updated", "active_model": agent.active_model, "config_synced": config_synced}
