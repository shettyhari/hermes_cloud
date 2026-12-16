from datetime import datetime, timezone
from typing import List
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import require_roles
from app.models.models import AgentActivityLog, ApprovalRequest, Role, ScheduledTask, SystemSetting, User
from app.schemas.schemas import (
    ApprovalDecisionRequest,
    ScheduledTaskCreate,
    ScheduledTaskOut,
    ScheduledTaskUpdate,
    SystemSettingsUpdate,
)

router = APIRouter(prefix="/api", tags=["settings"])


@router.get("/settings")
async def get_system_settings(
    _: User = Depends(require_roles("super_admin", "admin")),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(select(SystemSetting).order_by(SystemSetting.setting_key))
    return {
        s.setting_key: {"value": s.setting_value, "description": s.description, "updated_at": s.updated_at.isoformat()}
        for s in res.scalars().all()
    }


@router.put("/settings")
async def update_system_settings(
    payload: SystemSettingsUpdate,
    actor: User = Depends(require_roles("super_admin")),
    db: AsyncSession = Depends(get_db),
):
    for k, v in payload.settings.items():
        res = await db.execute(select(SystemSetting).where(SystemSetting.setting_key == k))
        existing = res.scalar_one_or_none()
        if existing:
            existing.setting_value = v
            existing.updated_by = actor.id
        else:
            db.add(SystemSetting(setting_key=k, setting_value=v, updated_by=actor.id))

    db.add(
        AgentActivityLog(
            user_id=actor.id,
            event_type="system_settings_updated",
            severity="info",
            message=f"Updated system settings: {', '.join(payload.settings.keys())}",
        )
    )
    await db.commit()
    return {"status": "updated"}


@router.get("/approvals")
async def list_approvals(
    _: User = Depends(require_roles("super_admin", "admin")),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(select(ApprovalRequest).order_by(ApprovalRequest.created_at.desc()).limit(100))
    return [
        {
            "id": str(r.id),
            "request_type": r.request_type,
            "channel_code": r.channel_code,
            "external_identifier": r.external_identifier,
            "display_name": r.display_name,
            "payload": r.payload,
            "status": r.status,
            "created_at": r.created_at.isoformat(),
        }
        for r in res.scalars().all()
    ]


@router.post("/approvals/{approval_id}/decide")
async def decide_approval(
    approval_id: uuid.UUID,
    payload: ApprovalDecisionRequest,
    actor: User = Depends(require_roles("super_admin", "admin")),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(select(ApprovalRequest).where(ApprovalRequest.id == approval_id))
    req = res.scalar_one_or_none()
    if not req:
        raise HTTPException(status_code=404, detail="Approval request not found")

    req.status = payload.decision
    req.reviewed_by = actor.id
    req.reviewed_at = datetime.now(timezone.utc)

    if payload.decision == "approved":
        target_user = None
        if payload.assign_user_id:
            u_res = await db.execute(select(User).where(User.id == payload.assign_user_id))
            target_user = u_res.scalar_one_or_none()
        else:
            # Bind to actor if personal assistant mode, or create a standard_user
            role_res = await db.execute(select(Role).where(Role.name == "standard_user"))
            std_role = role_res.scalar_one()
            target_user = User(
                email=f"{req.channel_code}_{req.external_identifier}@hermes.local",
                full_name=req.display_name or req.external_identifier,
                password_hash="!external-channel-only",
                role_id=std_role.id,
                is_active=True,
            )
            db.add(target_user)
            await db.flush()

        if target_user:
            if req.channel_code == "telegram":
                target_user.telegram_user_id = req.external_identifier
            elif req.channel_code == "whatsapp":
                target_user.whatsapp_phone = req.external_identifier

    db.add(
        AgentActivityLog(
            user_id=actor.id,
            event_type="approval_decided",
            severity="info",
            message=f"{payload.decision.upper()} {req.channel_code} access for {req.external_identifier}",
        )
    )
    await db.commit()
    return {"status": req.status}


def _to_task_out(task: ScheduledTask) -> ScheduledTaskOut:
    return ScheduledTaskOut(
        id=task.id,
        name=task.name,
        task_type=task.task_type,
        cron_expression=task.cron_expression,
        is_enabled=task.is_enabled,
        last_run_at=task.last_run_at,
        last_status=task.last_status,
        next_run_at=task.next_run_at,
        config=task.config or {},
        created_at=task.created_at,
    )


@router.get("/tasks", response_model=List[ScheduledTaskOut])
async def list_scheduled_tasks(
    _: User = Depends(require_roles("super_admin", "admin")),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(select(ScheduledTask).order_by(ScheduledTask.created_at.desc()))
    return [_to_task_out(t) for t in res.scalars().all()]


@router.post("/tasks", response_model=ScheduledTaskOut, status_code=status.HTTP_201_CREATED)
async def create_scheduled_task(
    payload: ScheduledTaskCreate,
    actor: User = Depends(require_roles("super_admin", "admin")),
    db: AsyncSession = Depends(get_db),
):
    existing = await db.execute(select(ScheduledTask).where(ScheduledTask.name == payload.name))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="Scheduled task with this name already exists")

    task = ScheduledTask(
        name=payload.name,
        task_type=payload.task_type,
        cron_expression=payload.cron_expression,
        is_enabled=payload.is_enabled,
        config=payload.config,
    )
    db.add(task)
    db.add(
        AgentActivityLog(
            user_id=actor.id,
            event_type="scheduled_task_created",
            severity="info",
            message=f"Created scheduled task '{payload.name}' ({payload.cron_expression})",
        )
    )
    await db.commit()
    await db.refresh(task)
    return _to_task_out(task)


@router.patch("/tasks/{task_id}", response_model=ScheduledTaskOut)
async def update_scheduled_task(
    task_id: uuid.UUID,
    payload: ScheduledTaskUpdate,
    actor: User = Depends(require_roles("super_admin", "admin")),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(select(ScheduledTask).where(ScheduledTask.id == task_id))
    task = res.scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=404, detail="Scheduled task not found")

    if payload.name is not None and payload.name != task.name:
        dup = await db.execute(select(ScheduledTask).where(ScheduledTask.name == payload.name))
        if dup.scalar_one_or_none():
            raise HTTPException(status_code=409, detail="Scheduled task with this name already exists")
        task.name = payload.name
    if payload.task_type is not None:
        task.task_type = payload.task_type
    if payload.cron_expression is not None:
        task.cron_expression = payload.cron_expression
    if payload.is_enabled is not None:
        task.is_enabled = payload.is_enabled
    if payload.config is not None:
        task.config = payload.config

    db.add(
        AgentActivityLog(
            user_id=actor.id,
            event_type="scheduled_task_updated",
            severity="info",
            message=f"Updated scheduled task '{task.name}'",
        )
    )
    await db.commit()
    await db.refresh(task)
    return _to_task_out(task)


@router.delete("/tasks/{task_id}")
async def delete_scheduled_task(
    task_id: uuid.UUID,
    actor: User = Depends(require_roles("super_admin", "admin")),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(select(ScheduledTask).where(ScheduledTask.id == task_id))
    task = res.scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=404, detail="Scheduled task not found")

    task_name = task.name
    await db.delete(task)
    db.add(
        AgentActivityLog(
            user_id=actor.id,
            event_type="scheduled_task_deleted",
            severity="info",
            message=f"Deleted scheduled task '{task_name}'",
        )
    )
    await db.commit()
    return {"id": str(task_id), "status": "deleted"}
