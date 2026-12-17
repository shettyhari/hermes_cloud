from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import hash_password
from app.models.models import (
    Agent,
    AgentProfile,
    AgentSetting,
    Channel,
    ChannelIntegration,
    Role,
    SystemSetting,
    User,
)

settings = get_settings()

DEFAULT_ROLES = [
    {
        "name": "super_admin",
        "description": "Full platform, infrastructure, security, and agent control.",
        "permissions": ["*"],
    },
    {
        "name": "admin",
        "description": "Manage users, approvals, channels, and agent operations.",
        "permissions": [
            "chat:use",
            "agent:view",
            "agent:control",
            "integrations:manage",
            "approvals:manage",
            "monitoring:view",
            "conversations:view_all",
        ],
    },
    {
        "name": "standard_user",
        "description": "Access AI chat and own conversations.",
        "permissions": ["chat:use", "conversations:view_own"],
    },
]

DEFAULT_CHANNELS = [
    {"code": "dashboard", "display_name": "Web Dashboard"},
    {"code": "telegram", "display_name": "Telegram Bot"},
    {"code": "whatsapp", "display_name": "WhatsApp Business"},
]


async def bootstrap_database(db: AsyncSession) -> None:
    # 1. Roles
    role_map = {}
    for role_def in DEFAULT_ROLES:
        res = await db.execute(select(Role).where(Role.name == role_def["name"]))
        role = res.scalar_one_or_none()
        if not role:
            role = Role(**role_def)
            db.add(role)
            await db.flush()
        role_map[role.name] = role

    # 2. Initial Super Admin
    res = await db.execute(select(User).where(User.email == settings.INITIAL_ADMIN_EMAIL))
    admin_user = res.scalar_one_or_none()
    if not admin_user:
        admin_user = User(
            email=settings.INITIAL_ADMIN_EMAIL,
            full_name=settings.INITIAL_ADMIN_NAME,
            password_hash=hash_password(settings.INITIAL_ADMIN_PASSWORD),
            role_id=role_map["super_admin"].id,
            is_active=True,
        )
        db.add(admin_user)
        await db.flush()

    # 3. Channels & Integrations
    channel_map = {}
    for ch_def in DEFAULT_CHANNELS:
        res = await db.execute(select(Channel).where(Channel.code == ch_def["code"]))
        ch = res.scalar_one_or_none()
        if not ch:
            ch = Channel(**ch_def)
            db.add(ch)
            await db.flush()
        channel_map[ch.code] = ch

    integrations_seed = [
        {
            "channel_id": channel_map["telegram"].id,
            "provider_name": "telegram_bot_api",
            "is_enabled": settings.TELEGRAM_ENABLED,
            "is_configured": bool(settings.TELEGRAM_BOT_TOKEN),
            "connection_status": "connected" if (settings.TELEGRAM_ENABLED and settings.TELEGRAM_BOT_TOKEN) else "disconnected",
            "config_metadata": {"webhook_path": "/api/webhooks/telegram", "require_user_approval": True},
            "secret_refs": {"bot_token": "TELEGRAM_BOT_TOKEN", "webhook_secret": "TELEGRAM_WEBHOOK_SECRET"},
        },
        {
            "channel_id": channel_map["whatsapp"].id,
            "provider_name": "meta_whatsapp_cloud",
            "is_enabled": settings.WHATSAPP_ENABLED,
            "is_configured": bool(settings.WHATSAPP_ACCESS_TOKEN and settings.WHATSAPP_PHONE_NUMBER_ID),
            "connection_status": "connected"
            if (settings.WHATSAPP_ENABLED and settings.WHATSAPP_ACCESS_TOKEN and settings.WHATSAPP_PHONE_NUMBER_ID)
            else "disconnected",
            "config_metadata": {
                "webhook_path": "/api/webhooks/whatsapp",
                "phone_number_id": settings.WHATSAPP_PHONE_NUMBER_ID or "",
                "business_account_id": settings.WHATSAPP_BUSINESS_ACCOUNT_ID or "",
                "require_sender_approval": True,
            },
            "secret_refs": {
                "access_token": "WHATSAPP_ACCESS_TOKEN",
                "app_secret": "WHATSAPP_APP_SECRET",
                "verify_token": "WHATSAPP_VERIFY_TOKEN",
            },
        },
        {
            "channel_id": channel_map["dashboard"].id,
            "provider_name": "openai",
            "is_enabled": True,
            "is_configured": bool(settings.OPENAI_API_KEY),
            "connection_status": "connected" if settings.OPENAI_API_KEY else "disconnected",
            "config_metadata": {"default_model": settings.HERMES_DEFAULT_MODEL},
            "secret_refs": {"api_key": "OPENAI_API_KEY"},
        },
    ]

    for integ in integrations_seed:
        res = await db.execute(
            select(ChannelIntegration).where(
                ChannelIntegration.channel_id == integ["channel_id"],
                ChannelIntegration.provider_name == integ["provider_name"],
            )
        )
        existing = res.scalar_one_or_none()
        if not existing:
            db.add(ChannelIntegration(**integ))

    # 4. Primary Hermes Agent
    res = await db.execute(select(Agent).where(Agent.name == "hermes-primary"))
    agent = res.scalar_one_or_none()
    if not agent:
        agent = Agent(
            name="hermes-primary",
            runtime_type="hermes-agent",
            status="unknown",
            endpoint_url=settings.HERMES_API_URL,
            active_model=settings.HERMES_DEFAULT_MODEL,
        )
        db.add(agent)
        await db.flush()

        for k, v in {
            "memory_enabled": True,
            "persist_sessions": True,
            "temperature": 0.7,
            "max_tokens": 4096,
        }.items():
            db.add(AgentSetting(agent_id=agent.id, setting_key=k, setting_value=v, is_sensitive=False))

    # 4b. The primary agent is the Hermes "default" profile, owned by the initial admin.
    res = await db.execute(select(AgentProfile).where(AgentProfile.agent_id == agent.id))
    existing_profile = res.scalar_one_or_none()
    if existing_profile and existing_profile.display_name == "Wilson (Default)":
        existing_profile.display_name = "Lumen (Default)"  # product renamed; keep user-chosen names
    if not existing_profile:
        db.add(
            AgentProfile(
                agent_id=agent.id,
                owner_user_id=admin_user.id,
                profile_name="default",
                display_name="Lumen (Default)",
                description="The main Hermes agent (default profile).",
                is_default=True,
                provisioning_status="ready",
            )
        )
    # Setups interrupted by a restart can never finish: let the user retry them.
    res = await db.execute(select(AgentProfile).where(AgentProfile.provisioning_status == "provisioning"))
    for stuck in res.scalars().all():
        stuck.provisioning_status = "error"
        stuck.last_error = "Setup was interrupted by a server restart. Retry to finish it."

    # 5. Default System Settings
    sys_defaults = {
        "backup_retention_days": (settings.BACKUP_RETENTION_DAYS, "Days to keep PostgreSQL & Hermes memory backups"),
        "log_retention_days": (settings.LOG_RETENTION_DAYS, "Days to keep activity and webhook logs"),
        "rate_limit_per_minute": (60, "Max messages per user per minute"),
    }
    for k, (val, desc) in sys_defaults.items():
        res = await db.execute(select(SystemSetting).where(SystemSetting.setting_key == k))
        if not res.scalar_one_or_none():
            db.add(SystemSetting(setting_key=k, setting_value=val, description=desc))

    await db.commit()
