"""
Hermes profile management: every dashboard agent is one Hermes profile served by the single
multiplexing gateway at /p/<profile>/ with its own model, provider key, SOUL.md, memory and
skills. Changes are applied on the host through the control bridge (HERMES_CONTROL_URL).
"""
import re
import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.crypto import decrypt_secret, encrypt_secret
from app.models.models import Agent, AgentProfile, ProviderCredential

settings = get_settings()

DEFAULT_PROFILE = "default"
PRIMARY_AGENT_NAME = "hermes-primary"


@dataclass(frozen=True)
class ProviderDef:
    id: str  # Hermes provider slug (model.provider)
    label: str
    env_var: str  # key name Hermes reads from the profile .env
    models_url: Optional[str]  # live model listing endpoint
    auth: str  # bearer | anthropic | google
    suggested_models: tuple
    key_hint: str


# Slugs verified against the Hermes provider registry (note: Hermes aliases "openai" to OpenRouter;
# direct OpenAI is "openai-api").
PROVIDERS: Dict[str, ProviderDef] = {
    p.id: p
    for p in [
        ProviderDef("openai-api", "OpenAI", "OPENAI_API_KEY", "https://api.openai.com/v1/models", "bearer",
                    ("gpt-4.1", "gpt-4.1-mini", "gpt-4o", "gpt-4o-mini", "o3", "o4-mini"), "sk-..."),
        ProviderDef("anthropic", "Anthropic", "ANTHROPIC_API_KEY", "https://api.anthropic.com/v1/models", "anthropic",
                    ("claude-sonnet-4-5", "claude-opus-4-1", "claude-haiku-4-5"), "sk-ant-..."),
        ProviderDef("openrouter", "OpenRouter", "OPENROUTER_API_KEY", "https://openrouter.ai/api/v1/models", "bearer",
                    ("anthropic/claude-sonnet-4.5", "openai/gpt-4.1", "google/gemini-2.5-pro",
                     "nousresearch/hermes-4-405b", "deepseek/deepseek-chat-v3.1"), "sk-or-..."),
        ProviderDef("gemini", "Google Gemini", "GOOGLE_API_KEY",
                    "https://generativelanguage.googleapis.com/v1beta/models", "google",
                    ("gemini-2.5-pro", "gemini-2.5-flash"), "AIza..."),
        ProviderDef("deepseek", "DeepSeek", "DEEPSEEK_API_KEY", "https://api.deepseek.com/models", "bearer",
                    ("deepseek-chat", "deepseek-reasoner"), "sk-..."),
        ProviderDef("groq", "Groq", "GROQ_API_KEY", "https://api.groq.com/openai/v1/models", "bearer",
                    ("llama-3.3-70b-versatile", "openai/gpt-oss-120b"), "gsk_..."),
        ProviderDef("xai", "xAI", "XAI_API_KEY", "https://api.x.ai/v1/models", "bearer",
                    ("grok-4", "grok-3-mini"), "xai-..."),
        ProviderDef("mistral", "Mistral", "MISTRAL_API_KEY", "https://api.mistral.ai/v1/models", "bearer",
                    ("mistral-large-latest", "mistral-small-latest"), "..."),
    ]
}


class HermesProfileError(Exception):
    pass


def provider_or_400(provider: str) -> ProviderDef:
    p = PROVIDERS.get(provider)
    if not p:
        raise HermesProfileError(f"Unknown provider '{provider}'")
    return p


def make_profile_name(display_name: str) -> str:
    """Hermes profile names: lowercase alphanumeric. Slug + random suffix keeps them unique."""
    slug = re.sub(r"[^a-z0-9]", "", display_name.lower())[:16]
    if not slug or not slug[0].isalpha():
        slug = "agent" + slug
    return f"{slug}{secrets.token_hex(3)}"


def new_api_server_key() -> str:
    return "hc_" + secrets.token_urlsafe(32)


# --- Control bridge client ---------------------------------------------------------------
async def _bridge(method: str, path: str, json: Optional[dict] = None, timeout: float = 30.0) -> Dict[str, Any]:
    if not settings.HERMES_CONTROL_URL:
        raise HermesProfileError("HERMES_CONTROL_URL is not configured; cannot manage Hermes profiles")
    headers = {"Authorization": f"Bearer {settings.HERMES_API_KEY}"} if settings.HERMES_API_KEY else {}
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.request(
                method, f"{settings.HERMES_CONTROL_URL.rstrip('/')}{path}", headers=headers, json=json
            )
    except httpx.HTTPError as exc:
        raise HermesProfileError(f"Hermes host bridge unreachable: {exc}") from exc
    try:
        data = resp.json()
    except ValueError:
        data = {"detail": resp.text[:300]}
    if resp.status_code >= 400:
        raise HermesProfileError(data.get("detail") or f"Bridge error {resp.status_code}")
    return data


async def bridge_list_profiles() -> Dict[str, Any]:
    return await _bridge("GET", "/profiles")


async def bridge_create_profile(name: str, description: str, apply: dict) -> Dict[str, Any]:
    return await _bridge("POST", "/profiles/create", {"name": name, "description": description, "apply": apply},
                         timeout=420.0)


async def bridge_apply(name: str, apply: dict) -> Dict[str, Any]:
    return await _bridge("POST", "/profiles/apply", {"name": name, "apply": apply}, timeout=200.0)


async def bridge_delete_profile(name: str) -> Dict[str, Any]:
    return await _bridge("POST", "/profiles/delete", {"name": name}, timeout=200.0)


# --- Building the settings payload for one agent -----------------------------------------
async def get_credential(db: AsyncSession, owner_id: uuid.UUID, provider: str) -> Optional[ProviderCredential]:
    res = await db.execute(
        select(ProviderCredential).where(
            ProviderCredential.owner_user_id == owner_id, ProviderCredential.provider == provider
        )
    )
    return res.scalar_one_or_none()


async def build_apply_payload(
    db: AsyncSession,
    profile: AgentProfile,
    *,
    include_server_key: bool = False,
    include_soul: bool = True,
) -> dict:
    """Desired Hermes state for `profile`: model/provider in config.yaml, the owner's provider
    key in .env, SOUL.md from the system prompt."""
    apply: dict = {"config": {}, "env": {}}
    if profile.provider:
        pdef = provider_or_400(profile.provider)
        apply["config"]["model.provider"] = profile.provider
        cred = await get_credential(db, profile.owner_user_id, profile.provider)
        if cred:
            apply["env"][pdef.env_var] = decrypt_secret(cred.key_encrypted)
    if profile.model:
        apply["config"]["model.default"] = profile.model
    if include_server_key and profile.api_server_key_encrypted and not profile.is_default:
        apply["env"]["API_SERVER_KEY"] = decrypt_secret(profile.api_server_key_encrypted)
    if include_soul and profile.system_prompt is not None:
        apply["soul"] = profile.system_prompt
    return apply


def mark_applied(profile: AgentProfile, result: Dict[str, Any]) -> None:
    state = result.get("state") or {}
    profile.provisioning_status = "ready"
    profile.last_error = None
    profile.last_applied_at = datetime.now(timezone.utc)
    if state.get("model"):
        profile.model = state["model"]
        profile.agent.active_model = state["model"]


# --- Runtime resolution (chat, skills, memory) -------------------------------------------
@dataclass
class AgentRuntime:
    agent: Agent
    profile: Optional[AgentProfile]
    base_url: str
    api_key: str
    data_dir: Path


def runtime_for(agent: Agent, profile: Optional[AgentProfile]) -> AgentRuntime:
    root = settings.HERMES_API_URL.rstrip("/")
    if profile is None or profile.is_default or profile.profile_name == DEFAULT_PROFILE:
        return AgentRuntime(agent, profile, root, settings.HERMES_API_KEY, Path(settings.HERMES_DATA_DIR))
    key = decrypt_secret(profile.api_server_key_encrypted) if profile.api_server_key_encrypted else ""
    return AgentRuntime(
        agent,
        profile,
        f"{root}/p/{profile.profile_name}",
        key,
        Path(settings.HERMES_DATA_DIR) / "profiles" / profile.profile_name,
    )


async def load_runtime(db: AsyncSession, agent: Agent) -> AgentRuntime:
    res = await db.execute(select(AgentProfile).where(AgentProfile.agent_id == agent.id))
    return runtime_for(agent, res.scalar_one_or_none())


# --- Live model listing from the provider ------------------------------------------------
async def list_provider_models(provider: str, api_key: str) -> List[str]:
    pdef = provider_or_400(provider)
    if not pdef.models_url:
        return list(pdef.suggested_models)
    headers: Dict[str, str] = {}
    params: Dict[str, str] = {}
    if pdef.auth == "bearer":
        headers["Authorization"] = f"Bearer {api_key}"
    elif pdef.auth == "anthropic":
        headers.update({"x-api-key": api_key, "anthropic-version": "2023-06-01"})
    elif pdef.auth == "google":
        params["key"] = api_key
        params["pageSize"] = "200"
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.get(pdef.models_url, headers=headers, params=params)
    if resp.status_code in (401, 403):
        raise HermesProfileError(f"{pdef.label} rejected the API key ({resp.status_code})")
    if resp.status_code >= 400:
        raise HermesProfileError(f"{pdef.label} model list failed ({resp.status_code})")
    data = resp.json()
    if pdef.auth == "google":
        ids = [m.get("name", "").removeprefix("models/") for m in data.get("models", [])
               if "generateContent" in (m.get("supportedGenerationMethods") or [])]
    else:
        ids = [m.get("id", "") for m in data.get("data", [])]
    return sorted({i for i in ids if i})


def new_encrypted_server_key() -> str:
    return encrypt_secret(new_api_server_key())
