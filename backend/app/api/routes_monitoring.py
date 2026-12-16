from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.models import (
    AgentActivityLog,
    ApiUsageLog,
    ChannelIntegration,
    Conversation,
    Message,
    User,
)
from app.services.monitoring_service import collect_server_metrics

router = APIRouter(prefix="/api", tags=["monitoring"])


@router.get("/health")
async def health():
    return {"status": "ok", "service": "hermes-cloud-backend"}


@router.get("/monitoring/metrics")
async def get_metrics(
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await collect_server_metrics(db)


@router.get("/monitoring/overview")
async def get_overview(
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    metrics = await collect_server_metrics(db)

    total_convs = (await db.execute(select(func.count(Conversation.id)))).scalar() or 0
    active_convs = (await db.execute(select(func.count(Conversation.id)).where(Conversation.status == "active"))).scalar() or 0
    total_msgs = (await db.execute(select(func.count(Message.id)))).scalar() or 0
    total_tokens = (await db.execute(select(func.coalesce(func.sum(ApiUsageLog.total_tokens), 0)))).scalar() or 0
    total_requests = (await db.execute(select(func.count(ApiUsageLog.id)))).scalar() or 0

    integ_res = await db.execute(select(ChannelIntegration))
    integrations = {i.provider_name: {"status": i.connection_status, "enabled": i.is_enabled} for i in integ_res.scalars().all()}

    act_res = await db.execute(select(AgentActivityLog).order_by(AgentActivityLog.created_at.desc()).limit(10))
    recent_activities = [
        {
            "id": str(a.id),
            "event_type": a.event_type,
            "severity": a.severity,
            "message": a.message,
            "created_at": a.created_at.isoformat(),
        }
        for a in act_res.scalars().all()
    ]

    err_res = await db.execute(
        select(AgentActivityLog)
        .where(AgentActivityLog.severity.in_(["error", "critical"]))
        .order_by(AgentActivityLog.created_at.desc())
        .limit(10)
    )
    recent_errors = [
        {
            "id": str(e.id),
            "event_type": e.event_type,
            "severity": e.severity,
            "message": e.message,
            "created_at": e.created_at.isoformat(),
        }
        for e in err_res.scalars().all()
    ]

    return {
        "metrics": metrics,
        "counts": {
            "total_conversations": total_convs,
            "active_conversations": active_convs,
            "total_messages": total_msgs,
            "total_tokens": int(total_tokens),
            "total_api_requests": total_requests,
        },
        "integrations": integrations,
        "recent_activities": recent_activities,
        "recent_errors": recent_errors,
    }


@router.get("/monitoring/logs")
async def get_activity_logs(
    severity: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(AgentActivityLog).order_by(AgentActivityLog.created_at.desc()).limit(limit)
    if severity:
        stmt = stmt.where(AgentActivityLog.severity == severity)
    res = await db.execute(stmt)
    return [
        {
            "id": str(a.id),
            "event_type": a.event_type,
            "severity": a.severity,
            "message": a.message,
            "details": a.details,
            "created_at": a.created_at.isoformat(),
        }
        for a in res.scalars().all()
    ]
