import json
from typing import List, Optional
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.models import Agent, AgentProfile, AgentSession, Channel, Conversation, Message, User
from app.schemas.schemas import (
    ChatMessageRequest,
    ConversationOut,
    ConversationUpdateRequest,
    CreateConversationRequest,
    MessageOut,
)
from app.api.routes_agents import get_accessible_profile
from app.services.hermes_profiles import PRIMARY_AGENT_NAME
from app.services.message_router import MessageRouter, NormalizedIncomingMessage

router = APIRouter(prefix="/api/chat", tags=["chat"])
router_engine = MessageRouter()


async def _agent_names(db: AsyncSession, agent_ids) -> dict:
    ids = list({a for a in agent_ids if a})
    if not ids:
        return {}
    res = await db.execute(select(AgentProfile.agent_id, AgentProfile.display_name).where(AgentProfile.agent_id.in_(ids)))
    return {aid: name for aid, name in res.all()}


async def _resolve_agent(db: AsyncSession, user: User, agent_id) -> Agent:
    """The agent to use for a new conversation: the requested one if the user may use it."""
    if agent_id:
        profile = await get_accessible_profile(db, user, agent_id)
        if profile.provisioning_status != "ready":
            raise HTTPException(status_code=409, detail="This agent is not ready yet")
        return profile.agent
    res = await db.execute(select(Agent).where(Agent.name == PRIMARY_AGENT_NAME))
    return res.scalar_one()


@router.get("/conversations", response_model=List[ConversationOut])
async def list_my_dashboard_conversations(
    q: Optional[str] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    ch_res = await db.execute(select(Channel).where(Channel.code == "dashboard"))
    channel = ch_res.scalar_one()

    stmt = (
        select(Conversation)
        .options(selectinload(Conversation.channel), selectinload(Conversation.user), selectinload(Conversation.session))
        .where(Conversation.user_id == current_user.id, Conversation.channel_id == channel.id)
        .order_by(Conversation.last_message_at.desc())
        .limit(100)
    )
    if q:
        stmt = stmt.where(Conversation.title.ilike(f"%{q}%"))

    res = await db.execute(stmt)
    convs = res.scalars().all()

    names = await _agent_names(db, [c.agent_id for c in convs])
    out: List[ConversationOut] = []
    for c in convs:
        cnt_res = await db.execute(select(func.count(Message.id)).where(Message.conversation_id == c.id))
        msg_count = cnt_res.scalar() or 0
        out.append(
            ConversationOut(
                id=c.id,
                title=c.title,
                channel_code=c.channel.code,
                user_email=c.user.email,
                user_name=c.user.full_name,
                status=c.status,
                hermes_session_key=c.session.hermes_session_key if c.session else None,
                agent_id=c.agent_id,
                agent_name=names.get(c.agent_id),
                last_message_at=c.last_message_at,
                created_at=c.created_at,
                message_count=msg_count,
            )
        )
    return out


@router.post("/conversations", response_model=ConversationOut)
async def create_conversation(
    payload: CreateConversationRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    ch_res = await db.execute(select(Channel).where(Channel.code == "dashboard"))
    channel = ch_res.scalar_one()
    agent = await _resolve_agent(db, current_user, payload.agent_id)

    conv = Conversation(
        user_id=current_user.id,
        channel_id=channel.id,
        agent_id=agent.id,
        title=payload.title[:255] or "New Conversation",
    )
    db.add(conv)
    await db.flush()

    session_key = f"hc:dashboard:{current_user.id}:{conv.id}"
    sess = AgentSession(
        conversation_id=conv.id,
        user_id=current_user.id,
        channel_id=channel.id,
        agent_id=agent.id,
        hermes_session_key=session_key,
    )
    db.add(sess)
    await db.commit()
    await db.refresh(conv)

    return ConversationOut(
        id=conv.id,
        title=conv.title,
        channel_code="dashboard",
        user_email=current_user.email,
        user_name=current_user.full_name,
        status=conv.status,
        hermes_session_key=session_key,
        agent_id=agent.id,
        agent_name=(await _agent_names(db, [agent.id])).get(agent.id),
        last_message_at=conv.last_message_at,
        created_at=conv.created_at,
        message_count=0,
    )


@router.patch("/conversations/{conversation_id}", response_model=ConversationOut)
async def rename_conversation(
    conversation_id: uuid.UUID,
    payload: ConversationUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    c_res = await db.execute(
        select(Conversation)
        .options(selectinload(Conversation.channel), selectinload(Conversation.user), selectinload(Conversation.session))
        .where(Conversation.id == conversation_id)
    )
    conv = c_res.scalar_one_or_none()
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")

    role_name = current_user.role.name if current_user.role else "standard_user"
    if conv.user_id != current_user.id and role_name not in ("super_admin", "admin"):
        raise HTTPException(status_code=403, detail="Access denied")

    new_title = payload.title.strip()[:255]
    if not new_title:
        raise HTTPException(status_code=400, detail="Title cannot be empty")
    conv.title = new_title
    await db.commit()
    await db.refresh(conv)

    cnt_res = await db.execute(select(func.count(Message.id)).where(Message.conversation_id == conv.id))
    return ConversationOut(
        id=conv.id,
        title=conv.title,
        channel_code=conv.channel.code,
        user_email=conv.user.email,
        user_name=conv.user.full_name,
        status=conv.status,
        hermes_session_key=conv.session.hermes_session_key if conv.session else None,
        last_message_at=conv.last_message_at,
        created_at=conv.created_at,
        message_count=cnt_res.scalar() or 0,
    )


@router.delete("/conversations/{conversation_id}")
async def delete_conversation(
    conversation_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    c_res = await db.execute(
        select(Conversation).options(selectinload(Conversation.session)).where(Conversation.id == conversation_id)
    )
    conv = c_res.scalar_one_or_none()
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")

    role_name = current_user.role.name if current_user.role else "standard_user"
    if conv.user_id != current_user.id and role_name not in ("super_admin", "admin"):
        raise HTTPException(status_code=403, detail="Access denied")

    await db.delete(conv)
    await db.commit()
    return {"id": str(conversation_id), "status": "deleted"}


@router.get("/conversations/{conversation_id}/messages", response_model=List[MessageOut])
async def get_conversation_messages(
    conversation_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    c_res = await db.execute(select(Conversation).where(Conversation.id == conversation_id))
    conv = c_res.scalar_one_or_none()
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")

    role_name = current_user.role.name if current_user.role else "standard_user"
    if conv.user_id != current_user.id and role_name not in ("super_admin", "admin"):
        raise HTTPException(status_code=403, detail="Access denied")

    m_res = await db.execute(
        select(Message).where(Message.conversation_id == conversation_id).order_by(Message.created_at.asc())
    )
    return [
        MessageOut(
            id=m.id,
            conversation_id=m.conversation_id,
            sender_type=m.sender_type,
            content=m.content,
            attachments=m.attachments,
            external_message_id=m.external_message_id,
            delivery_status=m.delivery_status,
            error_message=m.error_message,
            created_at=m.created_at,
        )
        for m in m_res.scalars().all()
    ]


@router.post("/stream")
async def stream_chat(
    payload: ChatMessageRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    agent_id = None
    if payload.agent_id and not payload.conversation_id:
        agent_id = (await _resolve_agent(db, current_user, payload.agent_id)).id

    incoming = NormalizedIncomingMessage(
        channel_code="dashboard",
        external_user_id=str(current_user.id),
        external_thread_id=str(payload.conversation_id or ""),
        external_message_id=None,
        display_name=current_user.full_name,
        content=payload.content,
        attachments=payload.attachments,
        user_id=current_user.id,
        conversation_id=payload.conversation_id,
        agent_id=agent_id,
    )

    async def event_generator():
        async for event in router_engine.stream_turn(db, current_user, incoming):
            yield f"data: {json.dumps(event)}\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")
