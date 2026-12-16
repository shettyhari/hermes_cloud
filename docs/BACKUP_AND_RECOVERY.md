# Backup and Recovery Guide

## 1. Automated Backups

`infrastructure/scripts/backup.sh` creates:
1. **PostgreSQL dump** (`hermes_cloud_<timestamp>.sql.gz`) via `pg_dump`.
2. **Hermes native memory archive** (`hermes_data_<timestamp>.tar.gz`) containing `MEMORY.md`, `USER.md`, `state.db`, `skills/`, and `config.yaml`.

Backups are stored in `/opt/hermes-backups/` with `0600` permissions and pruned after `BACKUP_RETENTION_DAYS` (default: 14 days).

### Manual Backup

```bash
cd /opt/hermes-cloud
./infrastructure/scripts/backup.sh
```

---

## 2. Restore Procedure

To restore PostgreSQL and Hermes native memory from a backup:

```bash
cd /opt/hermes-cloud
./infrastructure/scripts/restore.sh \
  /opt/hermes-backups/postgres/hermes_cloud_YYYYMMDD_HHMMSS.sql.gz \
  /opt/hermes-backups/hermes/hermes_data_YYYYMMDD_HHMMSS.tar.gz
```

---

## 3. Verification Test

After restoring, verify:
1. `docker compose ps` shows all 5 services healthy.
2. `curl -fsS https://your-domain.com/api/health` returns `200 OK`.
3. Existing conversations appear in the Dashboard and Hermes retains its `MEMORY.md` context.
