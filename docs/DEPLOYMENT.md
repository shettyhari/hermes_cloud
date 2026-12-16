# Production Deployment & Rollback Guide

## 1. Deploy on AWS Lightsail

1. Provision a **new** Ubuntu 24.04 LTS Lightsail instance (minimum 4 GB RAM / 2 vCPUs / 80 GB SSD; **8 GB RAM recommended**).
2. Attach a Static IP and point your domain `A` record to it.
3. Open **ONLY** ports `22`, `80`, and `443` in Lightsail Networking.
4. Run provisioning:
   ```bash
   ./infrastructure/scripts/setup-lightsail.sh
   newgrp docker
   ```
5. Copy project to `/opt/hermes-cloud`, configure `.env` (`chmod 600 .env`), and start:
   ```bash
   cd /opt/hermes-cloud
   docker compose up -d --build
   ```
6. Verify all 5 containers are healthy:
   ```bash
   docker compose ps
   curl -fsS https://<YOUR_DOMAIN>/api/health
   ```

---

## 2. Zero-Guesswork Rollback Procedure

If a deployment fails:
1. Run `./infrastructure/scripts/backup.sh` (or use the latest pre-deploy backup in `/opt/hermes-backups`).
2. Check out the previous known-good Git commit:
   ```bash
   git checkout <previous-commit-sha>
   docker compose up -d --build
   ```
3. If a database migration needs reverting:
   ```bash
   docker compose exec backend alembic downgrade -1
   ```
