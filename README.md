# HERMES CLOUD – Central AI Agent Management Platform

**Hermes Cloud** is a production-ready, cloud-hosted AI Agent Management Platform powered by the official **Nous Research Hermes Agent** (`NousResearch/hermes-agent`), running on **AWS Lightsail (Ubuntu 24.04 LTS)** with **PostgreSQL**, **FastAPI**, **Next.js**, and **Caddy HTTPS**.

All three interfaces — **Web Dashboard**, **Telegram Bot**, and **WhatsApp Business Cloud API** — route through one unified **Message Routing Engine** to a single persistent **Hermes Agent** runtime with strict per-user/per-channel session isolation.

---

## Project Structure

- `frontend/` — Next.js 15 + TypeScript + Tailwind CSS management dashboard
- `backend/` — FastAPI backend, unified message router, Hermes adapter, Telegram/WhatsApp webhooks, Alembic migrations
- `database/` — PostgreSQL 16 initialization & 17-table relational schema (`hermes_cloud`)
- `infrastructure/` — AWS Lightsail provisioning, Caddy HTTPS reverse proxy, systemd recovery, automated backup/restore, health monitoring
- `docs/` — Complete architecture, setup, API, Telegram, WhatsApp, deployment, and recovery documentation
- `docker-compose.yml` — Multi-service container orchestration
- `.env.example` — Environment configuration template

---

## Documentation Index

1. [System Architecture](docs/ARCHITECTURE.md)
2. [AWS Lightsail Setup](docs/AWS_LIGHTSAIL_SETUP.md)
3. [Hermes Agent Installation](docs/HERMES_INSTALLATION.md)
4. [Database Schema](docs/DATABASE_SCHEMA.md)
5. [API Documentation](docs/API_DOCUMENTATION.md)
6. [Telegram Bot Setup](docs/TELEGRAM_SETUP.md)
7. [WhatsApp Business Setup](docs/WHATSAPP_SETUP.md)
8. [Deployment Guide](docs/DEPLOYMENT.md)
9. [Backup & Recovery](docs/BACKUP_AND_RECOVERY.md)
