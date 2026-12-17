import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, AsyncIterator, Dict, List, Optional
import uuid

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.models import (
    Agent,
    AgentActivityLog,
    AgentSession,
    ApiUsageLog,
    ApprovalRequest,
    Channel,
    ChannelIntegration,
    Conversation,
    Message,
    ToolExecution,
    User,
    WebhookEvent,
)
from app.services.hermes_adapter import HermesAdapter
from app.services.hermes_profiles import PRIMARY_AGENT_NAME, load_runtime


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class NormalizedIncomingMessage:
    channel_code: str  # "dashboard" | "telegram" | "whatsapp"
    external_user_id: str
    external_thread_id: str
    external_message_id: Optional[str]
    display_name: str
    content: str
    attachments: List[Dict[str, Any]] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)
    user_id: Optional[uuid.UUID] = None
    conversation_id: Optional[uuid.UUID] = None
    agent_id: Optional[uuid.UUID] = None  # dashboard: agent for a NEW conversation (access-checked by caller)


class MessageRouter:
    """
    Central unified message-routing engine.
    Routes Dashboard, Telegram, and WhatsApp messages through one Hermes Agent runtime
    with strict per-user/per-channel session isolation, idempotency, and audit logging.
    """

    _session_locks: Dict[str, asyncio.Lock] = {}

    @classmethod
    def _get_lock(cls, session_key: str) -> asyncio.Lock:
        if session_key not in cls._session_locks:
            cls._session_locks[session_key] = asyncio.Lock()
        return cls._session_locks[session_key]

    async def check_and_record_webhook(
        self,
        db: AsyncSession,
        channel_code: str,
        external_event_id: str,
        event_type: str,
        payload: Dict[str, Any],
    ) -> Optional[WebhookEvent]:
        """Returns WebhookEvent if new, or None if duplicate (idempotent skip)."""
        event = WebhookEvent(
            channel_code=channel_code,
            external_event_id=external_event_id,
            event_type=event_type,
            payload=payload,
            processing_status="received",
        )
        db.add(event)
        try:
            await db.commit()
            await db.refresh(event)
            return event
        except IntegrityError:
            await db.rollback()
            return None

    async def resolve_authorized_user(
        self,
        db: AsyncSession,
        incoming: NormalizedIncomingMessage,
    ) -> Optional[User]:
        if incoming.user_id:
            res = await db.execute(select(User).where(User.id == incoming.user_id, User.is_active.is_(True)))
            return res.scalar_one_or_none()

        if incoming.channel_code == "telegram":
            res = await db.execute(
                select(User).where(User.telegram_user_id == incoming.external_user_id, User.is_active.is_(True))
            )
            user = res.scalar_one_or_none()
        elif incoming.channel_code == "whatsapp":
            res = await db.execute(
                select(User).where(User.whatsapp_phone == incoming.external_user_id, User.is_active.is_(True))
            )
            user = res.scalar_one_or_none()
        else:
            user = None

        if user:
            return user

        # Unauthorized external sender -> queue approval request if not already pending
        existing_req = await db.execute(
            select(ApprovalRequest).where(
                ApprovalRequest.channel_code == incoming.channel_code,
                ApprovalRequest.external_identifier == incoming.external_user_id,
                ApprovalRequest.status == "pending",
            )
        )
        if not existing_req.scalar_one_or_none():
            req_type = "telegram_user_access" if incoming.channel_code == "telegram" else "whatsapp_sender_access"
            db.add(
                ApprovalRequest(
                    request_type=req_type,
                    channel_code=incoming.channel_code,
                    external_identifier=incoming.external_user_id,
                    display_name=incoming.display_name,
                    payload={"sample_message": incoming.content[:200]},
                )
            )
            db.add(
                AgentActivityLog(
                    event_type="unauthorized_access_blocked",
                    severity="warning",
                    message=f"Blocked unauthorized {incoming.channel_code} sender: {incoming.external_user_id}",
                    details={"channel": incoming.channel_code, "sender": incoming.external_user_id},
                )
            )
            await db.commit()
        return None

    async def get_or_create_session(
        self,
        db: AsyncSession,
        user: User,
        incoming: NormalizedIncomingMessage,
    ) -> tuple[Conversation, AgentSession, Agent]:
        ch_res = await db.execute(select(Channel).where(Channel.code == incoming.channel_code))
        channel = ch_res.scalar_one()

        # New conversations use the requested agent (dashboard) or the primary agent; existing
        # conversations stay on the agent they were created with.
        agent_query = select(Agent).where(Agent.name == PRIMARY_AGENT_NAME)
        if incoming.agent_id:
            agent_query = select(Agent).where(Agent.id == incoming.agent_id)
        ag_res = await db.execute(agent_query)
        agent = ag_res.scalar_one()

        conversation: Optional[Conversation] = None
        if incoming.conversation_id:
            c_res = await db.execute(
                select(Conversation).where(
                    Conversation.id == incoming.conversation_id,
                    Conversation.user_id == user.id,
                )
            )
            conversation = c_res.scalar_one_or_none()
        elif incoming.external_thread_id:
            c_res = await db.execute(
                select(Conversation).where(
                    Conversation.user_id == user.id,
                    Conversation.channel_id == channel.id,
                    Conversation.external_thread_id == incoming.external_thread_id,
                    Conversation.status == "active",
                )
            )
            conversation = c_res.scalar_one_or_none()

        if not conversation:
            title = incoming.content.strip()[:60] or f"{channel.display_name} Chat"
            conversation = Conversation(
                user_id=user.id,
                channel_id=channel.id,
                agent_id=agent.id,
                title=title,
                external_thread_id=incoming.external_thread_id,
                status="active",
            )
            db.add(conversation)
            await db.flush()

        if conversation.agent_id != agent.id:
            ag_res = await db.execute(select(Agent).where(Agent.id == conversation.agent_id))
            agent = ag_res.scalar_one()

        sess_res = await db.execute(select(AgentSession).where(AgentSession.conversation_id == conversation.id))
        session = sess_res.scalar_one_or_none()
        if not session:
            session_key = f"hc:{incoming.channel_code}:{user.id}:{conversation.id}"
            session = AgentSession(
                conversation_id=conversation.id,
                user_id=user.id,
                channel_id=channel.id,
                agent_id=agent.id,
                hermes_session_key=session_key,
                is_active=True,
            )
            db.add(session)
            await db.flush()

        await db.commit()
        return conversation, session, agent

    async def _build_context_messages(self, db: AsyncSession, conversation_id: uuid.UUID, limit: int = 20) -> List[Dict[str, str]]:
        res = await db.execute(
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.created_at.desc())
            .limit(limit)
        )
        rows = list(reversed(res.scalars().all()))
        return [
            {"role": "assistant" if m.sender_type == "assistant" else "user", "content": m.content}
            for m in rows
            if m.sender_type in ("user", "assistant")
        ]

    async def _record_usage_and_activity(
        self,
        db: AsyncSession,
        agent: Agent,
        conversation: Conversation,
        user: User,
        channel_code: str,
        model: str,
        usage: Dict[str, int],
        latency_ms: int,
        status: str = "success",
        error_message: Optional[str] = None,
    ) -> None:
        db.add(
            ApiUsageLog(
                agent_id=agent.id,
                conversation_id=conversation.id,
                user_id=user.id,
                channel_code=channel_code,
                provider="openai",
                model=model,
                prompt_tokens=usage.get("prompt_tokens", 0),
                completion_tokens=usage.get("completion_tokens", 0),
                total_tokens=usage.get("total_tokens", 0),
                latency_ms=latency_ms,
                status=status,
                error_message=error_message,
            )
        )
        # Update channel integration last_activity_at
        integ_res = await db.execute(
            select(ChannelIntegration).where(ChannelIntegration.channel_id == conversation.channel_id)
        )
        for integ in integ_res.scalars().all():
            integ.last_activity_at = utcnow()
            if error_message:
                integ.last_error = error_message
        await db.commit()

    async def process_turn(
        self,
        db: AsyncSession,
        user: User,
        incoming: NormalizedIncomingMessage,
    ) -> Dict[str, Any]:
        """Synchronous turn for Telegram / WhatsApp / non-streaming API calls."""
        conversation, session, agent = await self.get_or_create_session(db, user, incoming)
        lock = self._get_lock(session.hermes_session_key)

        async with lock:
            user_msg = Message(
                conversation_id=conversation.id,
                agent_session_id=session.id,
                sender_type="user",
                content=incoming.content,
                attachments=incoming.attachments,
                external_message_id=incoming.external_message_id,
                delivery_status="delivered",
                metadata_json=incoming.metadata,
            )
            db.add(user_msg)
            conversation.last_message_at = utcnow()
            session.last_activity_at = utcnow()
            await db.commit()

            context_msgs = await self._build_context_messages(db, conversation.id)
            hermes = HermesAdapter(await load_runtime(db, agent))
            try:
                result = await hermes.chat_completion(
                    session_key=session.hermes_session_key,
                    messages=context_msgs,
                    model=None,
                )
                assistant_msg = Message(
                    conversation_id=conversation.id,
                    agent_session_id=session.id,
                    sender_type="assistant",
                    content=result["content"],
                    delivery_status="sent",
                )
                db.add(assistant_msg)
                conversation.last_message_at = utcnow()
                await db.commit()
                await db.refresh(assistant_msg)

                await self._record_usage_and_activity(
                    db,
                    agent,
                    conversation,
                    user,
                    incoming.channel_code,
                    result["model"],
                    result["usage"],
                    result["latency_ms"],
                )
                return {
                    "conversation_id": conversation.id,
                    "session_key": session.hermes_session_key,
                    "user_message": user_msg,
                    "assistant_message": assistant_msg,
                }
            except Exception as exc:
                err_text = str(exc)
                db.add(
                    AgentActivityLog(
                        agent_id=agent.id,
                        user_id=user.id,
                        event_type="hermes_inference_error",
                        severity="error",
                        message=err_text,
                        details={"channel": incoming.channel_code, "conversation_id": str(conversation.id)},
                    )
                )
                await self._record_usage_and_activity(
                    db,
                    agent,
                    conversation,
                    user,
                    incoming.channel_code,
                    agent.active_model,
                    {},
                    0,
                    status="error",
                    error_message=err_text,
                )
                raise

    async def stream_turn(
        self,
        db: AsyncSession,
        user: User,
        incoming: NormalizedIncomingMessage,
    ) -> AsyncIterator[Dict[str, Any]]:
        """Streaming turn for Dashboard SSE / WebSocket chat."""
        conversation, session, agent = await self.get_or_create_session(db, user, incoming)
        lock = self._get_lock(session.hermes_session_key)

        async with lock:
            user_msg = Message(
                conversation_id=conversation.id,
                agent_session_id=session.id,
                sender_type="user",
                content=incoming.content,
                attachments=incoming.attachments,
                delivery_status="delivered",
            )
            db.add(user_msg)
            conversation.last_message_at = utcnow()
            session.last_activity_at = utcnow()
            await db.commit()

            yield {
                "type": "session",
                "conversation_id": str(conversation.id),
                "session_key": session.hermes_session_key,
            }

            context_msgs = await self._build_context_messages(db, conversation.id)
            hermes = HermesAdapter(await load_runtime(db, agent))
            final_content = ""
            final_model = agent.active_model
            final_usage: Dict[str, int] = {}
            final_latency = 0

            try:
                async for event in hermes.stream_chat_completion(
                    session_key=session.hermes_session_key,
                    messages=context_msgs,
                    model=None,
                ):
                    if event["type"] == "tool_call":
                        db.add(
                            ToolExecution(
                                message_id=user_msg.id,
                                conversation_id=conversation.id,
                                agent_id=agent.id,
                                tool_name=event["tool_name"],
                                status="success",
                            )
                        )
                        await db.commit()
                        yield event
                    elif event["type"] == "token":
                        yield event
                    elif event["type"] == "done":
                        final_content = event["content"]
                        final_model = event["model"]
                        final_usage = event["usage"]
                        final_latency = event["latency_ms"]

                assistant_msg = Message(
                    conversation_id=conversation.id,
                    agent_session_id=session.id,
                    sender_type="assistant",
                    content=final_content,
                    delivery_status="delivered",
                )
                db.add(assistant_msg)
                conversation.last_message_at = utcnow()
                await db.commit()
                await db.refresh(assistant_msg)

                await self._record_usage_and_activity(
                    db,
                    agent,
                    conversation,
                    user,
                    incoming.channel_code,
                    final_model,
                    final_usage,
                    final_latency,
                )
                yield {
                    "type": "done",
                    "message_id": str(assistant_msg.id),
                    "conversation_id": str(conversation.id),
                    "usage": final_usage,
                    "latency_ms": final_latency,
                }
            except Exception as exc:
                err_text = str(exc)
                db.add(
                    AgentActivityLog(
                        agent_id=agent.id,
                        user_id=user.id,
                        event_type="hermes_stream_error",
                        severity="error",
                        message=err_text,
                        details={"conversation_id": str(conversation.id)},
                    )
                )
                await db.commit()
                yield {"type": "error", "message": err_text}
