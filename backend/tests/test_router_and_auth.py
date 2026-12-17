import os
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

# Configure test SQLite DB before importing app
os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///./test_hermes_cloud.db"
os.environ["COOKIE_SECURE"] = "false"

from app.core.bootstrap import bootstrap_database  # noqa: E402
from app.core.database import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.services.message_router import MessageRouter, NormalizedIncomingMessage  # noqa: E402


TEST_ENGINE = create_async_engine("sqlite+aiosqlite:///./test_hermes_cloud.db", echo=False)
TestSessionLocal = async_sessionmaker(bind=TEST_ENGINE, class_=AsyncSession, expire_on_commit=False)


async def override_get_db():
    async with TestSessionLocal() as session:
        yield session


app.dependency_overrides[get_db] = override_get_db


@pytest_asyncio.fixture(scope="module", autouse=True)
async def setup_test_db():
    async with TEST_ENGINE.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    async with TestSessionLocal() as db:
        await bootstrap_database(db)
    yield
    await TEST_ENGINE.dispose()
    if os.path.exists("test_hermes_cloud.db"):
        os.remove("test_hermes_cloud.db")


@pytest.mark.asyncio
async def test_health_and_auth_flow():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        r = await client.get("/api/health")
        assert r.status_code == 200
        assert r.json()["status"] == "ok"

        # Unauthenticated users cannot access protected routes
        r_unauth = await client.get("/api/monitoring/overview")
        assert r_unauth.status_code == 401

        # Login as seeded Super Admin
        r_login = await client.post(
            "/api/auth/login",
            json={"email": "admin@hermescloud.com", "password": "ChangeMe123!"},
        )
        assert r_login.status_code == 200
        data = r_login.json()
        assert data["user"]["role_name"] == "super_admin"
        token = data["access_token"]

        # Authenticated /me & overview
        headers = {"Authorization": f"Bearer {token}"}
        r_me = await client.get("/api/auth/me", headers=headers)
        assert r_me.status_code == 200

        r_over = await client.get("/api/monitoring/overview", headers=headers)
        assert r_over.status_code == 200
        assert "metrics" in r_over.json()
        assert "integrations" in r_over.json()


@pytest.mark.asyncio
async def test_webhook_idempotency_and_unauthorized_sender():
    router = MessageRouter()
    async with TestSessionLocal() as db:
        # First event succeeds
        ev1 = await router.check_and_record_webhook(db, "telegram", "upd-1001", "message", {"text": "hi"})
        assert ev1 is not None

        # Duplicate event is skipped
        ev2 = await router.check_and_record_webhook(db, "telegram", "upd-1001", "message", {"text": "hi"})
        assert ev2 is None

        # Unauthorized Telegram sender is blocked and queued for approval
        incoming = NormalizedIncomingMessage(
            channel_code="telegram",
            external_user_id="999888777",
            external_thread_id="999888777",
            external_message_id="msg-1",
            display_name="unknown_tg",
            content="Hello Hermes",
        )
        user = await router.resolve_authorized_user(db, incoming)
        assert user is None


async def _login_admin(client: AsyncClient) -> tuple[dict, str]:
    r_login = await client.post(
        "/api/auth/login",
        json={"email": "admin@hermescloud.com", "password": "ChangeMe123!"},
    )
    assert r_login.status_code == 200
    data = r_login.json()
    return {"Authorization": f"Bearer {data['access_token']}"}, data["user"]["id"]


@pytest.mark.asyncio
async def test_memory_and_skills_crud_and_path_protection(tmp_path, monkeypatch):
    from app.services import hermes_adapter

    monkeypatch.setattr(hermes_adapter.settings, "HERMES_DATA_DIR", str(tmp_path))
    (tmp_path / "state.db").write_text("sqlite", encoding="utf-8")
    (tmp_path / ".env").write_text("SECRET=1", encoding="utf-8")

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        headers, _ = await _login_admin(client)

        # Memory PUT allowlisted files
        r_put = await client.put(
            "/api/memory/file",
            headers=headers,
            json={"path": "MEMORY.md", "content": "# Memory\nHello Wilson"},
        )
        assert r_put.status_code == 200
        assert r_put.json()["status"] == "saved"

        r_sub = await client.put(
            "/api/memory/file",
            headers=headers,
            json={"path": "memories/notes.md", "content": "Note 1"},
        )
        assert r_sub.status_code == 200

        r_list = await client.get("/api/memory/files", headers=headers)
        assert r_list.status_code == 200
        paths = [f["path"] for f in r_list.json()["files"]]
        assert "MEMORY.md" in paths
        assert "memories/notes.md" in paths

        # Memory path traversal & protected files rejected
        for bad_path in ["../escape.md", "state.db", ".env", "config.yaml"]:
            r_bad_put = await client.put(
                "/api/memory/file",
                headers=headers,
                json={"path": bad_path, "content": "bad"},
            )
            assert r_bad_put.status_code == 400
            r_bad_del = await client.delete(f"/api/memory/file?path={bad_path}", headers=headers)
            assert r_bad_del.status_code == 400

        r_del = await client.delete("/api/memory/file?path=memories/notes.md", headers=headers)
        assert r_del.status_code == 200
        assert not (tmp_path / "memories" / "notes.md").exists()

        # Skills CRUD
        r_skill_create = await client.post(
            "/api/skills",
            headers=headers,
            json={"name": "custom-skill", "content": "# Custom Skill\nDoes things"},
        )
        assert r_skill_create.status_code == 201
        assert r_skill_create.json()["enabled"] is True

        r_skill_get = await client.get("/api/skills/custom-skill", headers=headers)
        assert r_skill_get.status_code == 200
        assert "Does things" in r_skill_get.json()["content"]

        r_skill_put = await client.put(
            "/api/skills/custom-skill",
            headers=headers,
            json={"content": "# Custom Skill\nUpdated"},
        )
        assert r_skill_put.status_code == 200
        assert "Updated" in r_skill_put.json()["description"]

        r_toggle_off = await client.patch("/api/skills/custom-skill/toggle", headers=headers)
        assert r_toggle_off.status_code == 200
        assert r_toggle_off.json()["enabled"] is False
        assert (tmp_path / "skills" / "custom-skill" / ".disabled").exists()

        r_toggle_on = await client.patch("/api/skills/custom-skill/toggle", headers=headers)
        assert r_toggle_on.status_code == 200
        assert r_toggle_on.json()["enabled"] is True

        r_skill_del = await client.delete("/api/skills/custom-skill", headers=headers)
        assert r_skill_del.status_code == 200
        assert not (tmp_path / "skills" / "custom-skill").exists()


@pytest.mark.asyncio
async def test_agent_config_sync_conversations_users_and_tasks_crud(tmp_path, monkeypatch):
    import yaml
    from app.services import hermes_adapter

    monkeypatch.setattr(hermes_adapter.settings, "HERMES_DATA_DIR", str(tmp_path))
    config_file = tmp_path / "config.yaml"
    config_file.write_text("model: gpt-4o\ntemperature: 0.2\n", encoding="utf-8")

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        headers, admin_id = await _login_admin(client)

        # Agent config sync
        r_agent = await client.put(
            "/api/agent/settings",
            headers=headers,
            json={"active_model": "gpt-4.1-mini", "settings": {"max_tokens": 2048}},
        )
        assert r_agent.status_code == 200
        assert r_agent.json()["config_synced"] is True
        parsed_cfg = yaml.safe_load(config_file.read_text(encoding="utf-8"))
        assert parsed_cfg["model"] == "gpt-4.1-mini"
        assert parsed_cfg["temperature"] == 0.2

        # Conversations rename & delete
        r_conv = await client.post(
            "/api/chat/conversations",
            headers=headers,
            json={"title": "Initial Title"},
        )
        assert r_conv.status_code == 200
        conv_id = r_conv.json()["id"]

        r_rename = await client.patch(
            f"/api/chat/conversations/{conv_id}",
            headers=headers,
            json={"title": "Renamed Title"},
        )
        assert r_rename.status_code == 200
        assert r_rename.json()["title"] == "Renamed Title"

        r_conv_del = await client.delete(f"/api/chat/conversations/{conv_id}", headers=headers)
        assert r_conv_del.status_code == 200

        r_conv_missing = await client.get(f"/api/chat/conversations/{conv_id}/messages", headers=headers)
        assert r_conv_missing.status_code == 404

        # Users delete (prevent self-deletion, allow deleting other user)
        r_self_del = await client.delete(f"/api/users/{admin_id}", headers=headers)
        assert r_self_del.status_code == 400

        r_user_create = await client.post(
            "/api/users",
            headers=headers,
            json={
                "email": "tempuser@hermescloud.com",
                "full_name": "Temp User",
                "password": "TempPassword123!",
                "role_name": "standard_user",
            },
        )
        assert r_user_create.status_code == 201
        temp_user_id = r_user_create.json()["id"]

        r_user_del = await client.delete(f"/api/users/{temp_user_id}", headers=headers)
        assert r_user_del.status_code == 200

        # Scheduled Tasks CRUD
        r_task_create = await client.post(
            "/api/tasks",
            headers=headers,
            json={
                "name": "nightly-sync",
                "task_type": "memory_compact",
                "cron_expression": "0 2 * * *",
                "is_enabled": True,
                "config": {"retention_days": 30},
            },
        )
        assert r_task_create.status_code == 201
        task_id = r_task_create.json()["id"]

        r_tasks_list = await client.get("/api/tasks", headers=headers)
        assert r_tasks_list.status_code == 200
        assert any(t["id"] == task_id for t in r_tasks_list.json())

        r_task_patch = await client.patch(
            f"/api/tasks/{task_id}",
            headers=headers,
            json={"is_enabled": False, "cron_expression": "0 3 * * *"},
        )
        assert r_task_patch.status_code == 200
        assert r_task_patch.json()["is_enabled"] is False
        assert r_task_patch.json()["cron_expression"] == "0 3 * * *"

        r_task_del = await client.delete(f"/api/tasks/{task_id}", headers=headers)
        assert r_task_del.status_code == 200


# --- Per-agent Hermes profiles, provider keys, ownership ------------------------------------
async def _login(client, email="admin@hermescloud.com", password="ChangeMe123!"):
    r = await client.post("/api/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.mark.asyncio
async def test_agents_keys_and_isolation(tmp_path, monkeypatch):
    import asyncio

    from app.api import routes_agents
    from app.core.crypto import decrypt_secret
    from app.models.models import Agent, AgentProfile
    from app.services import hermes_profiles

    calls = {"create": [], "apply": [], "delete": []}

    async def fake_create(name, description, apply):
        calls["create"].append((name, apply))
        return {"state": {"model": apply["config"].get("model.default"), "provider": "openai-api"}}

    async def fake_apply(name, apply):
        calls["apply"].append((name, apply))
        return {"state": {"model": (apply.get("config") or {}).get("model.default"), "soul": "x"}}

    async def fake_delete(name):
        calls["delete"].append(name)
        return {"status": "deleted"}

    monkeypatch.setattr(routes_agents, "bridge_create_profile", fake_create)
    monkeypatch.setattr(routes_agents, "bridge_apply", fake_apply)
    monkeypatch.setattr(routes_agents, "bridge_delete_profile", fake_delete)
    monkeypatch.setattr(hermes_profiles.settings, "HERMES_DATA_DIR", str(tmp_path))

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        admin = await _login(client)

        # Default agent is registered from bootstrap
        agents = (await client.get("/api/agents", headers=admin)).json()
        assert any(a["is_default"] and a["profile_name"] == "default" for a in agents)

        # Provider key: stored encrypted, never returned
        r = await client.put("/api/credentials/openai-api", headers=admin, json={"api_key": "sk-test-1234567890abcd"})
        assert r.status_code == 200 and r.json()["key_preview"] == "••••abcd"
        creds = (await client.get("/api/credentials", headers=admin)).json()
        assert creds[0]["provider"] == "openai-api" and "sk-test" not in str(creds)
        assert (await client.put("/api/credentials/nope", headers=admin, json={"api_key": "x" * 10})).status_code == 404
        providers = (await client.get("/api/providers", headers=admin)).json()
        assert next(p for p in providers if p["id"] == "openai-api")["has_key"] is True

        # Create agent -> provisioned in background with model, provider key, server key, SOUL
        r = await client.post("/api/agents", headers=admin, json={
            "display_name": "Sales Bot", "provider": "openai-api", "model": "gpt-4o-mini",
            "system_prompt": "You sell things."})
        assert r.status_code == 202, r.text
        agent = r.json()
        assert agent["status"] == "provisioning" and agent["profile_name"].startswith("salesbot")
        for _ in range(50):
            agent = (await client.get(f"/api/agents/{agent['id']}", headers=admin)).json()
            if agent["status"] != "provisioning":
                break
            await asyncio.sleep(0.05)
        assert agent["status"] == "ready", agent
        name, apply = calls["create"][0]
        assert name == agent["profile_name"]
        assert apply["config"] == {"model.provider": "openai-api", "model.default": "gpt-4o-mini"}
        assert apply["env"]["OPENAI_API_KEY"] == "sk-test-1234567890abcd"
        assert apply["env"]["API_SERVER_KEY"].startswith("hc_")
        assert apply["soul"] == "You sell things."

        # Runtime targets the profile prefix with its own key and data dir
        async with TestSessionLocal() as db:
            prof = (await db.execute(select(AgentProfile).where(AgentProfile.profile_name == name))).scalar_one()
            rt = hermes_profiles.runtime_for(await db.get(Agent, prof.agent_id), prof)
            assert rt.base_url.endswith(f"/p/{name}")
            assert rt.api_key == decrypt_secret(prof.api_server_key_encrypted)
            assert rt.data_dir == tmp_path / "profiles" / name

        # Update model -> applied to Hermes, SOUL untouched when not changed
        r = await client.patch(f"/api/agents/{agent['id']}", headers=admin, json={"model": "gpt-4.1"})
        assert r.status_code == 200 and r.json()["model"] == "gpt-4.1"
        assert calls["apply"][-1][1]["config"]["model.default"] == "gpt-4.1"
        assert "soul" not in calls["apply"][-1][1]

        # Chat conversation bound to the agent
        r = await client.post("/api/chat/conversations", headers=admin, json={"title": "t", "agent_id": agent["id"]})
        assert r.status_code == 200 and r.json()["agent_name"] == "Sales Bot"

        # Another user cannot see or use it
        r = await client.post("/api/users", headers=admin, json={
            "email": "u2@example.com", "full_name": "U Two", "password": "Password123!", "role_name": "standard_user"})
        assert r.status_code == 201, r.text
        user2 = await _login(client, "u2@example.com", "Password123!")
        assert (await client.get("/api/agents", headers=user2)).json() == []
        assert (await client.get(f"/api/agents/{agent['id']}", headers=user2)).status_code == 404
        assert (await client.post("/api/chat/conversations", headers=user2,
                                  json={"title": "x", "agent_id": agent["id"]})).status_code == 404
        assert (await client.get(f"/api/skills?agent_id={agent['id']}", headers=user2)).status_code == 404
        assert (await client.get("/api/credentials", headers=user2)).json() == []

        # Default agent cannot be deleted; others delete their profile and conversations
        default_id = next(a["id"] for a in agents if a["is_default"])
        assert (await client.delete(f"/api/agents/{default_id}", headers=admin)).status_code == 400
        assert (await client.delete(f"/api/agents/{agent['id']}", headers=admin)).status_code == 200
        assert calls["delete"] == [name]
        convs = (await client.get("/api/chat/conversations", headers=admin)).json()
        assert all(c.get("agent_id") != agent["id"] for c in convs)


def test_secret_files_not_readable_via_memory(tmp_path):
    from app.services.hermes_adapter import HermesAdapter, HermesAdapterError

    (tmp_path / ".env").write_text("OPENAI_API_KEY=sk-secret")
    (tmp_path / "profiles" / "abc123").mkdir(parents=True)
    (tmp_path / "profiles" / "abc123" / "MEMORY.md").write_text("other agent")
    (tmp_path / "MEMORY.md").write_text("mine")
    h = HermesAdapter()
    h.data_dir = tmp_path
    assert h.read_memory_file("MEMORY.md") == "mine"
    for path in (".env", "profiles/abc123/MEMORY.md", "auth.json"):
        with pytest.raises(HermesAdapterError):
            h.read_memory_file(path)
