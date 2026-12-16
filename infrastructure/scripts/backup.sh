#!/usr/bin/env bash
# =============================================================================
# Hermes Cloud - Automated Backup Script
# Backs up PostgreSQL (hermes_cloud) and Hermes native memory (/opt/hermes-cloud/data/hermes)
# =============================================================================
set -euo pipefail

APP_DIR="${APP_DIR:-/opt/hermes-cloud}"
BACKUP_DIR="${BACKUP_DIR:-/opt/hermes-backups}"
RETENTION_DAYS="${BACKUP_RETENTION_DAYS:-14}"
TIMESTAMP="$(date -u +%Y%m%d_%H%M%S)"

mkdir -p "$BACKUP_DIR/postgres" "$BACKUP_DIR/hermes"

# Load environment variables safely
if [ -f "$APP_DIR/.env" ]; then
  set -a
  # shellcheck disable=SC1091
  source "$APP_DIR/.env"
  set +a
fi

PG_USER="${POSTGRES_USER:-hermes_admin}"
PG_DB="${POSTGRES_DB:-hermes_cloud}"

echo "[$TIMESTAMP] Starting PostgreSQL backup..."
PG_DUMP_FILE="$BACKUP_DIR/postgres/${PG_DB}_${TIMESTAMP}.sql.gz"
docker compose -f "$APP_DIR/docker-compose.yml" exec -T postgres \
  pg_dump -U "$PG_USER" -d "$PG_DB" --no-owner --no-acl | gzip -9 > "$PG_DUMP_FILE"
chmod 600 "$PG_DUMP_FILE"
echo "[$TIMESTAMP] PostgreSQL backup saved: $PG_DUMP_FILE"

echo "[$TIMESTAMP] Starting Hermes native memory backup..."
HERMES_TAR_FILE="$BACKUP_DIR/hermes/hermes_data_${TIMESTAMP}.tar.gz"
tar -czf "$HERMES_TAR_FILE" -C "$APP_DIR/data" hermes
chmod 600 "$HERMES_TAR_FILE"
echo "[$TIMESTAMP] Hermes memory backup saved: $HERMES_TAR_FILE"

echo "[$TIMESTAMP] Pruning backups older than $RETENTION_DAYS days..."
find "$BACKUP_DIR/postgres" -type f -name "*.sql.gz" -mtime +"$RETENTION_DAYS" -delete
find "$BACKUP_DIR/hermes" -type f -name "*.tar.gz" -mtime +"$RETENTION_DAYS" -delete

echo "[$TIMESTAMP] Backup completed successfully."
