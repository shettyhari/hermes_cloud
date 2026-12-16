import os
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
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
