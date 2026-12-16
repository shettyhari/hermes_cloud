from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import get_current_user, require_roles
from app.models.models import AgentActivityLog, ChannelIntegration, User
from app.schemas.schemas import IntegrationUpdateRequest
from app.services.hermes_adapter import HermesAdapter
from app.services.telegram_service import TelegramService

router = APIRouter(prefix="/api/integrations", tags=["integrations"])
settings = get_settings()


@router.get("")
async def list_integrations(
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(ChannelIntegration).options(selectinload(ChannelIntegration.channel)).order_by(ChannelIntegration.provider_name)
    )
    items = []
    for i in res.scalars().all():
        items.append(
            {
                "id": str(i.id),
                "channel_code": i.channel.code,
                "provider_name": i.provider_name,
                "is_enabled": i.is_enabled,
                "is_configured": i.is_configured,
                "connection_status": i.connection_status,
                "config_metadata": i.config_metadata,
                "secret_refs": i.secret_refs,
                "last_activity_at": i.last_activity_at.isoformat() if i.last_activity_at else None,
                "last_error": i.last_error,
                "updated_at": i.updated_at.isoformat(),
            }
        )
    return {"integrations": items}


@router.patch("/{provider_name}")
async def update_integration(
    provider_name: str,
    payload: IntegrationUpdateRequest,
    actor: User = Depends(require_roles("super_admin", "admin")),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(select(ChannelIntegration).where(ChannelIntegration.provider_name == provider_name))
    integ = res.scalar_one_or_none()
    if not integ:
        raise HTTPException(status_code=404, detail="Integration not found")

    if payload.is_enabled is not None:
        integ.is_enabled = payload.is_enabled
    if payload.config_metadata:
        merged = dict(integ.config_metadata or {})
        merged.update(payload.config_metadata)
        integ.config_metadata = merged

    db.add(
        AgentActivityLog(
            user_id=actor.id,
            event_type="integration_updated",
            severity="info",
            message=f"Updated integration '{provider_name}' (enabled={integ.is_enabled})",
        )
    )
    await db.commit()
    return {"status": "updated", "provider_name": provider_name, "is_enabled": integ.is_enabled}


@router.post("/{provider_name}/test")
async def test_integration(
    provider_name: str,
    _: User = Depends(require_roles("super_admin", "admin")),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(select(ChannelIntegration).where(ChannelIntegration.provider_name == provider_name))
    integ = res.scalar_one_or_none()
    if not integ:
        raise HTTPException(status_code=404, detail="Integration not found")

    if provider_name == "telegram_bot_api":
        tg = TelegramService()
        info = await tg.get_me()
        ok = bool(info.get("ok"))
        integ.connection_status = "connected" if ok else "error"
        integ.last_error = None if ok else str(info)
        await db.commit()
        return {"ok": ok, "detail": info}

    if provider_name == "openai":
        hermes = HermesAdapter()
        models = await hermes.list_models()
        ok = len(models) > 0 or bool(settings.OPENAI_API_KEY)
        integ.connection_status = "connected" if ok else "disconnected"
        await db.commit()
        return {"ok": ok, "models_available": len(models)}

    if provider_name == "meta_whatsapp_cloud":
        configured = bool(settings.WHATSAPP_ACCESS_TOKEN and settings.WHATSAPP_PHONE_NUMBER_ID)
        integ.is_configured = configured
        integ.connection_status = "connected" if (configured and integ.is_enabled) else "disconnected"
        await db.commit()
        return {"ok": configured, "configured": configured}

    raise HTTPException(status_code=400, detail="Unsupported provider")


@router.post("/telegram/set-webhook")
async def setup_telegram_webhook(
    actor: User = Depends(require_roles("super_admin", "admin")),
    db: AsyncSession = Depends(get_db),
):
    if settings.DOMAIN_NAME == "localhost":
        raise HTTPException(status_code=400, detail="Set a public HTTPS DOMAIN_NAME in .env before registering Telegram webhook")
    webhook_url = f"https://{settings.DOMAIN_NAME}/api/webhooks/telegram"
    tg = TelegramService()
    result = await tg.set_webhook(webhook_url)
    db.add(
        AgentActivityLog(
            user_id=actor.id,
            event_type="telegram_webhook_configured",
            severity="info" if result.get("ok") else "error",
            message=f"Telegram setWebhook -> {webhook_url}",
            details=result,
        )
    )
    await db.commit()
    return result
