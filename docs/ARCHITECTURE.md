# HERMES CLOUD – System Architecture

## 1. Overview

Hermes Cloud is a centralized, self-hosted AI Agent Management Platform running on a dedicated **AWS Lightsail** instance (Ubuntu 24.04 LTS). It wraps the official **Nous Research Hermes Agent** (`NousResearch/hermes-agent`) in a production-ready, multi-channel architecture supporting:

1. **Web Management Dashboard** (Next.js + TypeScript + Tailwind CSS + shadcn/ui)
2. **Telegram Bot** (Official Telegram Bot API via Webhooks)
3. **WhatsApp Business** (Official Meta WhatsApp Business Cloud API via Webhooks)

All three interfaces route through a **single unified Message Routing Engine** in the FastAPI backend to **one central Hermes Agent runtime**, ensuring consistent capabilities, persistent native memory, and strict per-user/per-channel session isolation.

---

## 2. High-Level Architecture Diagram

```
+-------------------+      +-------------------+      +-------------------+
|   Web Dashboard   |      |   Telegram Bot    |      |  WhatsApp Cloud   |
|  (Next.js / WS)   |      |   (Webhook API)   |      |   (Meta Webhook)  |
+---------+---------+      +---------+---------+      +---------+---------+
          |                          |                          |
          +--------------------------+--------------------------+
                                     |
                                     v  HTTPS (443)
                       +-------------+-------------+
                       |    Caddy Reverse Proxy    |
                       | (Auto TLS / Let's Encrypt)|
                       +-------------+-------------+
                                     |
          +--------------------------+--------------------------+
          | / (UI)                                  /api, /ws   |
          v                                                     v
+---------+---------+                             +-------------+-------------+
|  Next.js Frontend |                             |      FastAPI Backend      |
|   (Port 3000)     |                             |        (Port 8000)        |
+-------------------+                             +-------------+-------------+
                                                                |
                    +-------------------------------------------+
                    |                                           |
                    v (Internal Docker Network)                 v (Internal Docker Network)
      +-------------+-------------+               +-------------+-------------+
      |   Hermes Agent Runtime    |               |   PostgreSQL 16 Database  |
      | (Official Gateway :8642)  |               |     (hermes_cloud :5432)  |
      |  - OpenAI API Provider    |               +---------------------------+
      |  - Native Memory (SQLite  |
      |    + MEMORY.md + USER.md) |
      |  - Skills & Tool Registry |
      +---------------------------+
```

---

## 3. Hermes Agent Integration Strategy

### Official Runtime Interface
Hermes Agent is deployed using the official container image (`ghcr.io/nousresearch/hermes-agent:latest`) running `hermes gateway` with its built-in **OpenAI-compatible API Server** enabled:

- `API_SERVER_ENABLED=true`
- `API_SERVER_HOST=0.0.0.0`
- `API_SERVER_PORT=8642`
- `API_SERVER_KEY=<internal-bearer-secret>`

### Supported Endpoints Used
- `GET /health` and `GET /health/detailed` — Runtime health, active session count, and resource diagnostics.
- `GET /v1/models` — Active model verification.
- `POST /v1/chat/completions` — Primary conversational interface with Server-Sent Events (SSE) streaming, tool execution progress, and `user` / session context routing.
- `POST /v1/responses` — Structured response turns where applicable.

### Why This Method
- **Zero terminal scraping:** Uses the officially supported HTTP/SSE API server.
- **Preserves native Hermes architecture:** Hermes retains full ownership of its `MEMORY.md`, `USER.md`, `state.db` (SQLite + FTS5), `skills/`, and tool execution loop.
- **Controlled access:** Port `8642` is bound strictly to the internal Docker network (`hermes_internal`) and is never exposed to the public internet.

### Memory Separation
- **Hermes Native Memory (`~/.hermes` / `/opt/data`):** Managed by Hermes itself (`MEMORY.md`, `USER.md`, `state.db`, `skills/`). The backend exposes read/inspect and controlled API-backed operations without unsafely overwriting internal files.
- **Application Database (`hermes_cloud` PostgreSQL):** Stores users, RBAC roles, channel configs, conversations, messages, delivery tracking, webhook idempotency logs, tool execution audit records, and API usage logs.

---

## 4. Unified Message Routing Engine

Every incoming message from **Dashboard**, **Telegram**, or **WhatsApp** is normalized into a single internal `NormalizedIncomingMessage` schema:

- `channel_type`: `"dashboard" | "telegram" | "whatsapp"`
- `external_user_id`: Platform-specific user ID (Dashboard user UUID, Telegram `chat_id`/`user_id`, WhatsApp `wa_id` phone number)
- `external_message_id`: Platform message ID (used for idempotency & delivery tracking)
- `content`: Text content + optional attachment metadata
- `metadata`: Channel-specific context (reply-to ID, media IDs, timestamps)

### Routing Guarantees
1. **Webhook Idempotency:** Incoming webhooks record `(channel_type, external_message_id)` in `webhook_events` with a unique constraint; duplicate retries are acknowledged (`200 OK`) and skipped.
2. **Authorization Gate:** Telegram user IDs and WhatsApp sender phone numbers are checked against authorized channel identities. Unauthorized senders are logged and queued into `approval_requests` (admin approval workflow) rather than reaching Hermes.
3. **Strict Session Isolation:** Each `(user_id, channel_id, conversation_id)` maps to a dedicated `agent_sessions` record with a deterministic `hermes_session_key` (`hc:<channel>:<user_uuid>:<conversation_uuid>`). Contexts are never mixed across users or channels.
4. **Controlled Concurrency & Retries:** Per-session async locking prevents race conditions on concurrent messages in the same conversation, while exponential backoff retries handle transient channel delivery failures.

---

## 5. Infrastructure & Sizing (AWS Lightsail)

- **OS:** Ubuntu 24.04 LTS
- **Minimum Spec:** 2 vCPUs, 4 GB RAM, 80 GB SSD, Static IP
- **Recommended Spec:** **8 GB RAM / 2 vCPUs** if enabling browser automation (Playwright/Chromium), large document processing, or heavy concurrent tool executions in Hermes.
- **Exposed Public Ports ONLY:**
  - `22/tcp` (SSH — key-only auth, UFW rate-limited)
  - `80/tcp` (HTTP — redirects to HTTPS)
  - `443/tcp` (HTTPS — Caddy reverse proxy)
- **Internal-Only Ports (Docker Network):**
  - `3000` (Next.js Frontend)
  - `8000` (FastAPI Backend)
  - `8642` (Hermes Agent API Server)
  - `5432` (PostgreSQL `hermes_cloud`)

---

## 6. Security & Secrets Management

- **No plaintext secrets in DB or Git:** OpenAI API keys, Telegram bot tokens, WhatsApp access tokens, and DB passwords are stored in environment secrets (`.env` with `0600` permissions on Lightsail, or fetched from AWS Secrets Manager when configured). Database tables store only non-secret configuration metadata and secret reference keys.
- **RBAC:** `super_admin`, `admin`, `standard_user` roles enforced via JWT + HttpOnly secure cookies.
- **Webhook Verification:**
  - Telegram: `X-Telegram-Bot-Api-Secret-Token` header verification.
  - WhatsApp: `X-Hub-Signature-256` HMAC-SHA256 payload signature verification + hub challenge verification.
- **No unrestricted shell:** The dashboard never exposes raw shell execution. Sensitive agent lifecycle actions (start/stop/restart, config updates, user approvals) require authenticated Admin/Super Admin roles and audit logging.
