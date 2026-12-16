# HERMES CLOUD – PostgreSQL Database Schema

Database Name: `hermes_cloud`  
Engine: PostgreSQL 16 (with `pgcrypto` / `uuid-ossp` for UUIDv4 generation)

---

## 1. Entity Overview (17 Core Tables)

| # | Table | Purpose |
|---|-------|---------|
| 1 | `roles` | RBAC role definitions (`super_admin`, `admin`, `standard_user`) |
| 2 | `users` | Platform user accounts, hashed passwords, active status |
| 3 | `user_permissions` | Granular per-user permission overrides |
| 4 | `agents` | Registered Hermes Agent runtime instances & status |
| 5 | `agent_settings` | Non-secret agent configuration (default model, memory mode, runtime flags) |
| 6 | `channels` | Supported channel types (`dashboard`, `telegram`, `whatsapp`, extensible) |
| 7 | `channel_integrations` | Channel connection state, non-secret metadata, secret ref keys, health |
| 8 | `conversations` | Logical conversation threads across all channels |
| 9 | `agent_sessions` | Maps `(user, channel, conversation)` to isolated Hermes session keys |
| 10 | `messages` | Normalized incoming/outgoing messages with delivery & read status |
| 11 | `tool_executions` | Tool/skill invocation logs, duration, success/failure status |
| 12 | `agent_activity_logs` | Audit & operational event log for agent actions and admin controls |
| 13 | `approval_requests` | Admin approval queue for new Telegram/WhatsApp senders & sensitive actions |
| 14 | `system_settings` | Global platform settings (retention days, rate limits, backup schedule) |
| 15 | `scheduled_tasks` | Scheduled/cron tasks & backup job tracking |
| 16 | `webhook_events` | Raw webhook audit & `(channel, external_event_id)` idempotency lock |
| 17 | `api_usage_logs` | Token usage, latency, model, and estimated cost tracking per request |

---

## 2. Key Design Guarantees

- **UUID Primary Keys:** Every table uses `UUID` primary keys (`gen_random_uuid()`).
- **Indexed Conversation History:** Composite indexes on `(conversation_id, created_at)` and `(user_id, channel_id, updated_at)` for fast pagination and search.
- **Session Isolation:** `agent_sessions.hermes_session_key` is unique per `(conversation_id)` and strictly scoped to a single `user_id` and `channel_id`.
- **Delivery Tracking:** `messages` tracks `delivery_status` (`pending`, `sent`, `delivered`, `read`, `failed`), `external_message_id`, `retry_count`, and `error_message`.
- **Secret Hygiene:** No plaintext API keys, bot tokens, or passwords are stored in any table. Integration tables store `secret_ref` identifiers pointing to environment/AWS Secrets Manager entries.
- **Data Retention:** `system_settings` defines configurable retention windows for `webhook_events`, `api_usage_logs`, and `agent_activity_logs`.
