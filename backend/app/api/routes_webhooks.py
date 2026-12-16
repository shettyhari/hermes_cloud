from datetime import datetime, timezone
import json
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Query, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import AsyncSessionLocal, get_db
from app.services.message_router import MessageRouter, NormalizedIncomingMessage
from app.services.telegram_service import TelegramService
from app.services.whatsapp_service import WhatsAppService

router = APIRouter(prefix="/api/webhooks", tags=["webhooks"])
settings = get_settings()
message_router = MessageRouter()


async def _handle_telegram_message(incoming: NormalizedIncomingMessage, webhook_event_id) -> None:
    tg = TelegramService()
    async with AsyncSessionLocal() as db:
        user = await message_router.resolve_authorized_user(db, incoming)
        if not user:
            await tg.send_message(
                incoming.external_thread_id,
                "Access pending administrator approval. Your Telegram ID has been queued for review.",
            )
            return

        result = await message_router.process_turn(db, user, incoming)
        reply_text = result["assistant_message"].content
        sent_id = await tg.send_message(incoming.external_thread_id, reply_text)
        if sent_id:
            result["assistant_message"].external_message_id = sent_id
            result["assistant_message"].delivery_status = "delivered"
            await db.commit()


@router.post("/telegram")
async def telegram_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
    x_telegram_bot_api_secret_token: Optional[str] = Header(default=None),
    db: AsyncSession = Depends(get_db),
):
    tg = TelegramService()
    if settings.TELEGRAM_WEBHOOK_SECRET and not tg.verify_webhook_secret(x_telegram_bot_api_secret_token):
        raise HTTPException(status_code=403, detail="Invalid Telegram webhook secret")

    payload = await request.json()
    update_id = str(payload.get("update_id", ""))
    if not update_id:
        return {"ok": True}

    event = await message_router.check_and_record_webhook(db, "telegram", update_id, "update", payload)
    if not event:
        return {"ok": True, "duplicate": True}

    msg = payload.get("message") or payload.get("edited_message")
    if not msg:
        event.processing_status = "processed"
        event.processed_at = datetime.now(timezone.utc)
        await db.commit()
        return {"ok": True}

    sender = msg.get("from") or {}
    chat = msg.get("chat") or {}
    text = msg.get("text") or msg.get("caption") or ""
    if not text:
        return {"ok": True}

    incoming = NormalizedIncomingMessage(
        channel_code="telegram",
        external_user_id=str(sender.get("id", "")),
        external_thread_id=str(chat.get("id", "")),
        external_message_id=str(msg.get("message_id", "")),
        display_name=sender.get("username") or sender.get("first_name") or "Telegram User",
        content=text,
        metadata={"chat_type": chat.get("type")},
    )
    event.processing_status = "processed"
    event.processed_at = datetime.now(timezone.utc)
    await db.commit()

    background_tasks.add_task(_handle_telegram_message, incoming, event.id)
    return {"ok": True}


@router.get("/whatsapp")
async def whatsapp_verify(
    hub_mode: Optional[str] = Query(default=None, alias="hub.mode"),
    hub_verify_token: Optional[str] = Query(default=None, alias="hub.verify_token"),
    hub_challenge: Optional[str] = Query(default=None, alias="hub.challenge"),
):
    wa = WhatsAppService()
    if wa.verify_challenge(hub_mode, hub_verify_token):
        return Response(content=hub_challenge or "", media_type="text/plain")
    raise HTTPException(status_code=403, detail="WhatsApp verification failed")


async def _handle_whatsapp_message(incoming: NormalizedIncomingMessage) -> None:
    wa = WhatsAppService()
    async with AsyncSessionLocal() as db:
        if incoming.external_message_id:
            await wa.mark_read(incoming.external_message_id)

        user = await message_router.resolve_authorized_user(db, incoming)
        if not user:
            await wa.send_message(
                incoming.external_user_id,
                "Access pending administrator approval. Your WhatsApp number has been queued for review.",
            )
            return

        result = await message_router.process_turn(db, user, incoming)
        wamid = await wa.send_message(incoming.external_user_id, result["assistant_message"].content)
        if wamid:
            result["assistant_message"].external_message_id = wamid
            result["assistant_message"].delivery_status = "sent"
            await db.commit()


@router.post("/whatsapp")
async def whatsapp_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
    x_hub_signature_256: Optional[str] = Header(default=None),
    db: AsyncSession = Depends(get_db),
):
    raw_body = await request.body()
    wa = WhatsAppService()
    if settings.WHATSAPP_APP_SECRET and not wa.verify_signature(raw_body, x_hub_signature_256):
        raise HTTPException(status_code=403, detail="Invalid WhatsApp signature")

    payload = json.loads(raw_body.decode("utf-8"))
    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            value = change.get("value") or {}
            contacts = {c.get("wa_id"): c.get("profile", {}).get("name") for c in value.get("contacts", [])}
            for msg in value.get("messages", []):
                wamid = msg.get("id", "")
                if not wamid:
                    continue
                event = await message_router.check_and_record_webhook(db, "whatsapp", wamid, msg.get("type", "text"), msg)
                if not event:
                    continue

                from_phone = msg.get("from", "")
                text = (msg.get("text") or {}).get("body", "")
                if not text:
                    continue

                incoming = NormalizedIncomingMessage(
                    channel_code="whatsapp",
                    external_user_id=from_phone,
                    external_thread_id=from_phone,
                    external_message_id=wamid,
                    display_name=contacts.get(from_phone) or from_phone,
                    content=text,
                )
                event.processing_status = "processed"
                event.processed_at = datetime.now(timezone.utc)
                await db.commit()
                background_tasks.add_task(_handle_whatsapp_message, incoming)

    return {"status": "ok"}
