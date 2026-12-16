# Hermes Cloud – REST & SSE API Documentation

Base URL: `https://<YOUR_DOMAIN>/api`

All protected endpoints accept either an HttpOnly session cookie (`hermes_access_token`) or `Authorization: Bearer <token>`.

---

## Authentication & Users
- `POST /api/auth/login` — Authenticate with email & password; sets HttpOnly cookie and returns JWT.
- `POST /api/auth/logout` — Clears session cookie.
- `GET /api/auth/me` — Returns current authenticated user & role.
- `GET /api/users` — *(Admin/Super Admin)* List users.
- `POST /api/users` — *(Admin/Super Admin)* Create user with role (`super_admin`, `admin`, `standard_user`).
- `PATCH /api/users/{user_id}` — *(Admin/Super Admin)* Update user role, status, Telegram ID, or WhatsApp phone.

## AI Chat (Dashboard -> Hermes)
- `GET /api/chat/conversations` — List & search user's dashboard conversations.
- `POST /api/chat/conversations` — Create a new conversation & isolated `agent_sessions` record.
- `GET /api/chat/conversations/{id}/messages` — Retrieve ordered message history.
- `POST /api/chat/stream` — Server-Sent Events (SSE) stream directly from Hermes Agent (`/v1/chat/completions`).

## Agent Management
- `GET /api/agent/status` — Live Hermes health, container state, active model, skills count, active sessions.
- `POST /api/agent/control/{action}` — *(Admin/Super Admin)* `start`, `stop`, or `restart` the `hermes-agent` container.
- `GET /api/agent/logs` — *(Admin/Super Admin)* Tail Hermes container logs.
- `PUT /api/agent/settings` — *(Admin/Super Admin)* Update active model and runtime settings.

## Skills, Tools & Memory
- `GET /api/skills` — List installed Hermes skills & configured runtime tools.
- `GET /api/skills/executions` — Recent tool execution audit logs.
- `GET /api/memory/files` — List native Hermes memory files (`MEMORY.md`, `USER.md`, `state.db`).
- `GET /api/memory/file?path=...` — Read-only view of a native memory file.
- `GET /api/memory/search?q=...` — Search across native text memory files.

## Conversations, Integrations, Monitoring & Settings
- `GET /api/conversations` — Cross-channel conversation search & filter (`channel_code`, `q`, `user_id`).
- `GET /api/integrations` — Status cards for `telegram_bot_api`, `meta_whatsapp_cloud`, `openai`.
- `PATCH /api/integrations/{provider_name}` — Enable/disable or update non-secret metadata.
- `POST /api/integrations/{provider_name}/test` — Verify live connectivity.
- `POST /api/integrations/telegram/set-webhook` — Register Telegram webhook URL.
- `GET /api/health` — Public health check.
- `GET /api/monitoring/overview` — Live overview metrics, counts, recent activities & errors.
- `GET /api/monitoring/metrics` — Real-time CPU, RAM, Disk, Uptime, DB & Hermes latency.
- `GET /api/monitoring/logs` — Activity & error logs.
- `GET /api/approvals` / `POST /api/approvals/{id}/decide` — Approve or reject new Telegram/WhatsApp senders.
- `GET /api/settings` / `PUT /api/settings` — System & retention settings.

## Webhooks
- `POST /api/webhooks/telegram` — Official Telegram Bot API webhook (verified via `X-Telegram-Bot-Api-Secret-Token`).
- `GET /api/webhooks/whatsapp` — Meta WhatsApp Cloud API hub verification challenge.
- `POST /api/webhooks/whatsapp` — Official Meta WhatsApp Cloud API webhook (verified via `X-Hub-Signature-256`).
