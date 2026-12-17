from datetime import datetime
from typing import Any, Dict, List, Optional
import uuid
from pydantic import BaseModel, EmailStr, Field


# --- Auth & Users ---
class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=6)


class UserOut(BaseModel):
    id: uuid.UUID
    email: str
    full_name: str
    role_name: str
    is_active: bool
    telegram_user_id: Optional[str] = None
    whatsapp_phone: Optional[str] = None
    last_login_at: Optional[datetime] = None
    created_at: datetime


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class UserCreate(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=1, max_length=150)
    password: str = Field(min_length=8)
    role_name: str = "standard_user"
    telegram_user_id: Optional[str] = None
    whatsapp_phone: Optional[str] = None


class UserUpdate(BaseModel):
    full_name: Optional[str] = None
    role_name: Optional[str] = None
    is_active: Optional[bool] = None
    telegram_user_id: Optional[str] = None
    whatsapp_phone: Optional[str] = None


# --- Chat & Conversations ---
class CreateConversationRequest(BaseModel):
    title: str = "New Conversation"
    agent_id: Optional[uuid.UUID] = None


class ChatMessageRequest(BaseModel):
    content: str = Field(min_length=1)
    conversation_id: Optional[uuid.UUID] = None
    agent_id: Optional[uuid.UUID] = None
    attachments: List[Dict[str, Any]] = Field(default_factory=list)


class MessageOut(BaseModel):
    id: uuid.UUID
    conversation_id: uuid.UUID
    sender_type: str
    content: str
    attachments: List[Dict[str, Any]] = Field(default_factory=list)
    external_message_id: Optional[str] = None
    delivery_status: str
    error_message: Optional[str] = None
    created_at: datetime


class ConversationOut(BaseModel):
    id: uuid.UUID
    title: str
    channel_code: str
    user_email: str
    user_name: str
    status: str
    hermes_session_key: Optional[str] = None
    agent_id: Optional[uuid.UUID] = None
    agent_name: Optional[str] = None
    last_message_at: datetime
    created_at: datetime
    message_count: int = 0


# --- Agent & Settings ---
class AgentSettingsUpdate(BaseModel):
    active_model: Optional[str] = None
    settings: Dict[str, Any] = Field(default_factory=dict)


class IntegrationUpdateRequest(BaseModel):
    is_enabled: Optional[bool] = None
    config_metadata: Dict[str, Any] = Field(default_factory=dict)


class ApprovalDecisionRequest(BaseModel):
    decision: str = Field(pattern="^(approved|rejected)$")
    assign_user_id: Optional[uuid.UUID] = None


class SystemSettingsUpdate(BaseModel):
    settings: Dict[str, Any]


# --- Memory & Skills ---
class MemoryFileWriteRequest(BaseModel):
    path: str = Field(min_length=1, max_length=255)
    content: str


class SkillCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    content: str


class SkillUpdateRequest(BaseModel):
    content: str


class ConversationUpdateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=255)


# --- Scheduled Tasks ---
class ScheduledTaskCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    task_type: str = Field(min_length=1, max_length=64)
    cron_expression: str = Field(min_length=1, max_length=64)
    is_enabled: bool = True
    config: Dict[str, Any] = Field(default_factory=dict)


class ScheduledTaskUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    task_type: Optional[str] = Field(default=None, min_length=1, max_length=64)
    cron_expression: Optional[str] = Field(default=None, min_length=1, max_length=64)
    is_enabled: Optional[bool] = None
    config: Optional[Dict[str, Any]] = None


class ScheduledTaskOut(BaseModel):
    id: uuid.UUID
    name: str
    task_type: str
    cron_expression: str
    is_enabled: bool
    last_run_at: Optional[datetime] = None
    last_status: Optional[str] = None
    next_run_at: Optional[datetime] = None
    config: Dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
