# Official Hermes Agent Installation & Runtime Guide

Hermes Cloud runs the official **Nous Research Hermes Agent** (`https://github.com/NousResearch/hermes-agent`, `https://hermes-agent.nousresearch.com/`) as its sole AI agent runtime.

---

## 1. Containerized Deployment (Recommended for Hermes Cloud)

In `docker-compose.yml`, the `hermes-agent` service uses the official image:

```yaml
image: ghcr.io/nousresearch/hermes-agent:latest
command: ["hermes", "gateway"]
```

### Key Environment Variables
- `OPENAI_API_KEY`: Your OpenAI API key (stored in `.env`, never in the database).
- `OPENAI_MODEL`: Default model (e.g., `gpt-4o`).
- `API_SERVER_ENABLED=true`: Enables Hermes's built-in OpenAI-compatible HTTP/SSE API server on port `8642`.
- `API_SERVER_HOST=0.0.0.0`: Binds inside the internal Docker network (`hermes_internal`).
- `API_SERVER_KEY`: Internal bearer token shared only with the FastAPI backend.
- `HERMES_UID=10000` / `HERMES_GID=10000`: Non-root container user matching `/opt/hermes-cloud/data/hermes`.

### Persistent Native Memory & Skills
`./data/hermes` is mounted to `/opt/data` inside the container, preserving:
- `MEMORY.md` — Durable agent memory
- `USER.md` — User preferences & profile
- `state.db` — SQLite + FTS5 cross-session memory database
- `skills/` — Installed and self-created Hermes skills
- `config.yaml` — Hermes runtime configuration

> **Important:** Never run multiple Hermes gateway instances against the same `/opt/data` directory concurrently.

---

## 2. Independent Verification Commands (On Lightsail)

After starting `hermes-agent`:

```bash
# 1. Check container health
docker compose ps hermes-agent

# 2. Verify Hermes internal health endpoint from backend network
docker compose exec hermes-agent curl -fsS http://127.0.0.1:8642/health

# 3. Verify detailed diagnostics (sessions, memory, uptime)
docker compose exec hermes-agent curl -fsS \
  -H "Authorization: Bearer $HERMES_API_KEY" \
  http://127.0.0.1:8642/health/detailed

# 4. Verify OpenAI connection & model listing
docker compose exec hermes-agent curl -fsS \
  -H "Authorization: Bearer $HERMES_API_KEY" \
  http://127.0.0.1:8642/v1/models

# 5. Interactive CLI test inside the container
docker compose exec -it hermes-agent hermes --version
```
