"""
Agents, provider API keys and model providers.

Every agent is a Hermes profile owned by one user (multi-tenant ready): its model, provider,
API key and system prompt (SOUL.md) are stored here and applied to Hermes on the host through
the control bridge. Users manage their own agents and keys; super_admin/admin see all agents.
"""
import asyncio
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.crypto import decrypt_secret, encrypt_secret
from app.core.database import AsyncSessionLocal, get_db
from app.core.security import get_current_user
from app.models.models import (
    Agent,
    AgentActivityLog,
    AgentProfile,
    AgentSession,
    Conversation,
    ProviderCredential,
    User,
)
from app.services.hermes_profiles import (
    PROVIDERS,
    HermesProfileError,
    bridge_apply,
    bridge_create_profile,
    bridge_delete_profile,
    build_apply_payload,
    get_credential,
    list_provider_models,
    make_profile_name,
    mark_applied,
    new_encrypted_server_key,
    provider_or_400,
)

router = APIRouter(prefix="/api", tags=["agents"])

ADMIN_ROLES = ("super_admin", "admin")
_background_tasks: set = set()


# --- Schemas ---------------------------------------------------------------------------------
class AgentCreate(BaseModel):
    display_name: str = Field(min_length=1, max_length=100)
    description: Optional[str] = Field(default=None, max_length=500)
    provider: Optional[str] = None
    model: Optional[str] = Field(default=None, max_length=200)
    system_prompt: Optional[str] = Field(default=None, max_length=20000)


class AgentUpdate(BaseModel):
    display_name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    description: Optional[str] = Field(default=None, max_length=500)
    provider: Optional[str] = None
    model: Optional[str] = Field(default=None, max_length=200)
    system_prompt: Optional[str] = Field(default=None, max_length=20000)


class CredentialUpsert(BaseModel):
    api_key: str = Field(min_length=8, max_length=500)
    label: Optional[str] = Field(default=None, max_length=120)


# --- Helpers ---------------------------------------------------------------------------------
def _role(user: User) -> str:
    return user.role.name if user.role else "standard_user"


def _is_admin(user: User) -> bool:
    return _role(user) in ADMIN_ROLES


def _http(exc: Exception, code: int = 502) -> HTTPException:
    return HTTPException(status_code=code, detail=str(exc))


def _agent_out(p: AgentProfile, owner_email: Optional[str] = None) -> Dict[str, Any]:
    return {
        "id": str(p.agent_id),
        "display_name": p.display_name,
        "description": p.description,
        "profile_name": p.profile_name,
        "provider": p.provider,
        "provider_label": PROVIDERS[p.provider].label if p.provider in PROVIDERS else p.provider,
        "model": p.model,
        "system_prompt": p.system_prompt,
        "is_default": p.is_default,
        "status": p.provisioning_status,
        "last_error": p.last_error,
        "last_applied_at": p.last_applied_at.isoformat() if p.last_applied_at else None,
        "owner_user_id": str(p.owner_user_id),
        "owner_email": owner_email,
        "created_at": p.created_at.isoformat(),
    }


async def get_accessible_profile(db: AsyncSession, user: User, agent_id: uuid.UUID) -> AgentProfile:
    res = await db.execute(
        select(AgentProfile).options(selectinload(AgentProfile.agent)).where(AgentProfile.agent_id == agent_id)
    )
    profile = res.scalar_one_or_none()
    if not profile or (profile.owner_user_id != user.id and not _is_admin(user)):
        raise HTTPException(status_code=404, detail="Agent not found")
    return profile


async def _log(db: AsyncSession, user: Optional[User], agent_id: Optional[uuid.UUID], event: str, msg: str,
               severity: str = "info") -> None:
    db.add(AgentActivityLog(agent_id=agent_id, user_id=user.id if user else None, event_type=event,
                            severity=severity, message=msg))


def _spawn(coro) -> None:
    task = asyncio.create_task(coro)
    _background_tasks.add(task)
    task.add_done_callback(_background_tasks.discard)


async def _provision(agent_id: uuid.UUID) -> None:
    """Background: create the Hermes profile (slow on small hosts) and apply its settings."""
    async with AsyncSessionLocal() as db:
        res = await db.execute(
            select(AgentProfile).options(selectinload(AgentProfile.agent)).where(AgentProfile.agent_id == agent_id)
        )
        profile = res.scalar_one_or_none()
        if not profile:
            return
        try:
            apply = await build_apply_payload(db, profile, include_server_key=True)
            result = await bridge_create_profile(profile.profile_name, profile.description or "", apply)
            mark_applied(profile, result)
            profile.agent.status = "online"
            await _log(db, None, agent_id, "agent_provisioned", f"Hermes profile '{profile.profile_name}' created")
        except Exception as exc:  # noqa: BLE001 - surface any failure on the agent card
            profile.provisioning_status = "error"
            profile.last_error = str(exc)[:1000]
            await _log(db, None, agent_id, "agent_provision_failed", str(exc)[:500], "error")
        await db.commit()


async def _reapply_owner_agents(owner_id: uuid.UUID, provider: str, remove_env: Optional[str] = None) -> None:
    """Background: push a changed/removed provider key to every agent of the owner using it."""
    async with AsyncSessionLocal() as db:
        res = await db.execute(
            select(AgentProfile).options(selectinload(AgentProfile.agent)).where(
                AgentProfile.owner_user_id == owner_id,
                AgentProfile.provider == provider,
                AgentProfile.provisioning_status.in_(("ready", "error")),
            )
        )
        for profile in res.scalars().all():
            try:
                if remove_env:
                    apply = {"env_unset": [remove_env]}
                else:
                    apply = await build_apply_payload(db, profile, include_soul=False)
                mark_applied(profile, await bridge_apply(profile.profile_name, apply))
            except Exception as exc:  # noqa: BLE001
                profile.last_error = f"Key update not applied: {exc}"[:1000]
        await db.commit()


# --- Providers & credentials -----------------------------------------------------------------
@router.get("/providers")
async def list_providers(current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    res = await db.execute(select(ProviderCredential.provider).where(ProviderCredential.owner_user_id == current_user.id))
    have = set(res.scalars().all())
    return [
        {
            "id": p.id,
            "label": p.label,
            "env_var": p.env_var,
            "key_hint": p.key_hint,
            "suggested_models": list(p.suggested_models),
            "has_key": p.id in have,
        }
        for p in PROVIDERS.values()
    ]


@router.get("/providers/{provider}/models")
async def provider_models(provider: str, current_user: User = Depends(get_current_user),
                          db: AsyncSession = Depends(get_db)):
    try:
        pdef = provider_or_400(provider)
    except HermesProfileError as exc:
        raise _http(exc, 404)
    cred = await get_credential(db, current_user.id, provider)
    if not cred:
        return {"provider": provider, "source": "suggested", "models": list(pdef.suggested_models)}
    try:
        models = await list_provider_models(provider, decrypt_secret(cred.key_encrypted))
        return {"provider": provider, "source": "live", "models": models or list(pdef.suggested_models)}
    except Exception as exc:  # noqa: BLE001
        return {"provider": provider, "source": "suggested", "models": list(pdef.suggested_models),
                "warning": str(exc)[:300]}


@router.get("/credentials")
async def list_credentials(current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    res = await db.execute(
        select(ProviderCredential).where(ProviderCredential.owner_user_id == current_user.id)
        .order_by(ProviderCredential.provider)
    )
    return [
        {
            "provider": c.provider,
            "provider_label": PROVIDERS[c.provider].label if c.provider in PROVIDERS else c.provider,
            "label": c.label,
            "key_preview": f"••••{c.key_last4}",
            "last_verify_status": c.last_verify_status,
            "last_verified_at": c.last_verified_at.isoformat() if c.last_verified_at else None,
            "updated_at": c.updated_at.isoformat(),
        }
        for c in res.scalars().all()
    ]


@router.put("/credentials/{provider}")
async def upsert_credential(provider: str, payload: CredentialUpsert,
                            current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    try:
        provider_or_400(provider)
    except HermesProfileError as exc:
        raise _http(exc, 404)
    key = payload.api_key.strip()
    if any(ch.isspace() for ch in key):
        raise HTTPException(status_code=400, detail="API key must not contain spaces or line breaks")
    cred = await get_credential(db, current_user.id, provider)
    if cred:
        cred.key_encrypted = encrypt_secret(key)
        cred.key_last4 = key[-4:]
        cred.label = payload.label
        cred.last_verify_status = None
    else:
        cred = ProviderCredential(owner_user_id=current_user.id, provider=provider, label=payload.label,
                                  key_encrypted=encrypt_secret(key), key_last4=key[-4:])
        db.add(cred)
    await _log(db, current_user, None, "provider_key_saved", f"API key for {provider} saved")
    await db.commit()
    _spawn(_reapply_owner_agents(current_user.id, provider))
    return {"provider": provider, "status": "saved", "key_preview": f"••••{key[-4:]}"}


@router.delete("/credentials/{provider}")
async def delete_credential(provider: str, current_user: User = Depends(get_current_user),
                            db: AsyncSession = Depends(get_db)):
    cred = await get_credential(db, current_user.id, provider)
    if not cred:
        raise HTTPException(status_code=404, detail="No key saved for this provider")
    await db.delete(cred)
    await _log(db, current_user, None, "provider_key_deleted", f"API key for {provider} deleted")
    await db.commit()
    if provider in PROVIDERS:
        _spawn(_reapply_owner_agents(current_user.id, provider, remove_env=PROVIDERS[provider].env_var))
    return {"provider": provider, "status": "deleted"}


@router.post("/credentials/{provider}/test")
async def test_credential(provider: str, current_user: User = Depends(get_current_user),
                          db: AsyncSession = Depends(get_db)):
    cred = await get_credential(db, current_user.id, provider)
    if not cred:
        raise HTTPException(status_code=404, detail="No key saved for this provider")
    try:
        models = await list_provider_models(provider, decrypt_secret(cred.key_encrypted))
        ok, detail = True, f"Key works: {len(models)} models available"
    except Exception as exc:  # noqa: BLE001
        ok, detail = False, str(exc)[:300]
    cred.last_verify_status = "valid" if ok else "invalid"
    cred.last_verified_at = datetime.now(timezone.utc)
    await db.commit()
    return {"provider": provider, "ok": ok, "detail": detail}


# --- Agents ----------------------------------------------------------------------------------
@router.get("/agents")
async def list_agents(current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    stmt = select(AgentProfile, User.email).join(User, User.id == AgentProfile.owner_user_id)
    if not _is_admin(current_user):
        stmt = stmt.where(AgentProfile.owner_user_id == current_user.id)
    res = await db.execute(stmt.order_by(AgentProfile.is_default.desc(), AgentProfile.created_at))
    return [_agent_out(p, email) for p, email in res.all()]


@router.post("/agents", status_code=status.HTTP_202_ACCEPTED)
async def create_agent(payload: AgentCreate, current_user: User = Depends(get_current_user),
                       db: AsyncSession = Depends(get_db)):
    if payload.provider:
        try:
            provider_or_400(payload.provider)
        except HermesProfileError as exc:
            raise _http(exc, 400)
    profile_name = make_profile_name(payload.display_name)
    agent = Agent(
        name=f"agent-{profile_name}",
        runtime_type="hermes-profile",
        status="provisioning",
        endpoint_url=f"/p/{profile_name}",
        active_model=(payload.model or "")[:100] or "hermes-agent",
    )
    db.add(agent)
    await db.flush()
    profile = AgentProfile(
        agent_id=agent.id,
        owner_user_id=current_user.id,
        profile_name=profile_name,
        display_name=payload.display_name.strip(),
        description=payload.description,
        provider=payload.provider,
        model=payload.model,
        system_prompt=payload.system_prompt,
        api_server_key_encrypted=new_encrypted_server_key(),
        provisioning_status="provisioning",
    )
    db.add(profile)
    await _log(db, current_user, agent.id, "agent_created", f"Agent '{profile.display_name}' requested")
    await db.commit()
    _spawn(_provision(agent.id))
    return _agent_out(profile, current_user.email)


@router.get("/agents/{agent_id}")
async def get_agent(agent_id: uuid.UUID, current_user: User = Depends(get_current_user),
                    db: AsyncSession = Depends(get_db)):
    return _agent_out(await get_accessible_profile(db, current_user, agent_id))


@router.post("/agents/{agent_id}/sync")
async def sync_agent(agent_id: uuid.UUID, current_user: User = Depends(get_current_user),
                     db: AsyncSession = Depends(get_db)):
    """Read the agent's live settings back from Hermes (model, provider, SOUL.md, key names)."""
    profile = await get_accessible_profile(db, current_user, agent_id)
    if profile.provisioning_status == "provisioning":
        raise HTTPException(status_code=409, detail="Agent is still being set up")
    try:
        result = await bridge_apply(profile.profile_name, {"read": True})
    except HermesProfileError as exc:
        raise _http(exc)
    state = result.get("state") or {}
    if state.get("provider"):
        profile.provider = state["provider"]
    if state.get("model"):
        profile.model = state["model"]
        profile.agent.active_model = state["model"][:100]
    profile.system_prompt = state.get("soul", profile.system_prompt)
    await db.commit()
    out = _agent_out(profile)
    out["hermes_env_keys"] = [k for k in state.get("env_keys", []) if k.endswith(("_API_KEY", "_TOKEN"))]
    return out


@router.patch("/agents/{agent_id}")
async def update_agent(agent_id: uuid.UUID, payload: AgentUpdate, current_user: User = Depends(get_current_user),
                       db: AsyncSession = Depends(get_db)):
    profile = await get_accessible_profile(db, current_user, agent_id)
    if profile.provisioning_status == "provisioning":
        raise HTTPException(status_code=409, detail="Agent is still being set up")
    changes = payload.model_dump(exclude_unset=True)
    if changes.get("provider"):
        try:
            provider_or_400(changes["provider"])
        except HermesProfileError as exc:
            raise _http(exc, 400)
    for field in ("display_name", "description"):
        if field in changes and changes[field] is not None:
            setattr(profile, field, changes[field])

    hermes_fields = {k: v for k, v in changes.items() if k in ("provider", "model", "system_prompt")}
    if hermes_fields:
        for k, v in hermes_fields.items():
            setattr(profile, k, v)
        apply = await build_apply_payload(db, profile, include_soul="system_prompt" in hermes_fields)
        try:
            mark_applied(profile, await bridge_apply(profile.profile_name, apply))
        except HermesProfileError as exc:
            await db.rollback()
            raise _http(exc)
    await _log(db, current_user, agent_id, "agent_updated",
               f"Agent '{profile.display_name}' updated: {', '.join(changes) or 'no changes'}")
    await db.commit()
    return _agent_out(profile)


@router.post("/agents/{agent_id}/retry", status_code=status.HTTP_202_ACCEPTED)
async def retry_agent(agent_id: uuid.UUID, current_user: User = Depends(get_current_user),
                      db: AsyncSession = Depends(get_db)):
    profile = await get_accessible_profile(db, current_user, agent_id)
    if profile.is_default or profile.provisioning_status != "error":
        raise HTTPException(status_code=409, detail="Only a failed agent setup can be retried")
    # The profile may already exist from the failed attempt: remove it, then create again.
    try:
        await bridge_delete_profile(profile.profile_name)
    except HermesProfileError:
        pass
    profile.provisioning_status = "provisioning"
    profile.last_error = None
    await db.commit()
    _spawn(_provision(agent_id))
    return _agent_out(profile)


@router.delete("/agents/{agent_id}")
async def delete_agent(agent_id: uuid.UUID, current_user: User = Depends(get_current_user),
                       db: AsyncSession = Depends(get_db)):
    profile = await get_accessible_profile(db, current_user, agent_id)
    if profile.is_default:
        raise HTTPException(status_code=400, detail="The default agent cannot be deleted")
    if profile.provisioning_status == "provisioning":
        raise HTTPException(status_code=409, detail="Agent is still being set up; try again when it finishes")
    try:
        await bridge_delete_profile(profile.profile_name)
    except HermesProfileError as exc:
        raise _http(exc)
    name = profile.display_name
    await db.execute(delete(Conversation).where(Conversation.agent_id == agent_id))
    await db.execute(delete(AgentSession).where(AgentSession.agent_id == agent_id))
    await db.execute(delete(AgentProfile).where(AgentProfile.agent_id == agent_id))
    await db.execute(delete(Agent).where(Agent.id == agent_id))
    await _log(db, current_user, None, "agent_deleted", f"Agent '{name}' and its Hermes profile deleted")
    await db.commit()
    return {"id": str(agent_id), "status": "deleted"}


# --- Per-agent adapter for skills & memory routes (?agent_id=...) -----------------------------
async def agent_adapter(
    agent_id: Optional[uuid.UUID] = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """HermesAdapter for the requested agent's profile, or the default profile when omitted."""
    from app.services.hermes_adapter import HermesAdapter
    from app.services.hermes_profiles import runtime_for

    if not agent_id:
        return HermesAdapter()
    profile = await get_accessible_profile(db, current_user, agent_id)
    if profile.provisioning_status == "provisioning":
        raise HTTPException(status_code=409, detail="Agent is still being set up")
    return HermesAdapter(runtime_for(profile.agent, profile))
