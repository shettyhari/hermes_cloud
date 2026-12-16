from typing import List, Optional
import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.models import Channel, Conversation, Message, User
from app.schemas.schemas import ConversationOut

router = APIRouter(prefix="/api/conversations", tags=["conversations"])


@router.get("", response_model=List[ConversationOut])
async def list_all_conversations(
    channel_code: Optional[str] = Query(default=None),
    q: Optional[str] = Query(default=None),
    user_id: Optional[uuid.UUID] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    role_name = current_user.role.name if current_user.role else "standard_user"
    stmt = (
        select(Conversation)
        .options(selectinload(Conversation.channel), selectinload(Conversation.user), selectinload(Conversation.session))
        .order_by(Conversation.last_message_at.desc())
        .limit(100)
    )
    if role_name not in ("super_admin", "admin"):
        stmt = stmt.where(Conversation.user_id == current_user.id)
    elif user_id:
        stmt = stmt.where(Conversation.user_id == user_id)

    if channel_code:
        ch_res = await db.execute(select(Channel).where(Channel.code == channel_code))
        ch = ch_res.scalar_one_or_none()
        if ch:
            stmt = stmt.where(Conversation.channel_id == ch.id)
        else:
            return []

    if q:
        stmt = stmt.where(Conversation.title.ilike(f"%{q}%"))

    res = await db.execute(stmt)
    convs = res.scalars().all()
    out: List[ConversationOut] = []
    for c in convs:
        cnt_res = await db.execute(select(func.count(Message.id)).where(Message.conversation_id == c.id))
        out.append(
            ConversationOut(
                id=c.id,
                title=c.title,
                channel_code=c.channel.code,
                user_email=c.user.email,
                user_name=c.user.full_name,
                status=c.status,
                hermes_session_key=c.session.hermes_session_key if c.session else None,
                last_message_at=c.last_message_at,
                created_at=c.created_at,
                message_count=cnt_res.scalar() or 0,
            )
        )
    return out
