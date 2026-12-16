#!/usr/bin/env bash
# =============================================================================
# Hermes Cloud - Backup Restore Script
# Usage: ./restore.sh <postgres_dump.sql.gz> [hermes_data.tar.gz]
# =============================================================================
set -euo pipefail

if [ $# -lt 1 ]; then
  echo "Usage: $0 <postgres_dump.sql.gz> [hermes_data.tar.gz]"
  exit 1
fi

PG_DUMP_FILE="$1"
HERMES_TAR_FILE="${2:-}"
APP_DIR="${APP_DIR:-/opt/hermes-cloud}"

if [ ! -f "$PG_DUMP_FILE" ]; then
  echo "ERROR: PostgreSQL dump file not found: $PG_DUMP_FILE"
  exit 1
fi

if [ -f "$APP_DIR/.env" ]; then
  set -a
  # shellcheck disable=SC1091
  source "$APP_DIR/.env"
  set +a
fi

PG_USER="${POSTGRES_USER:-hermes_admin}"
PG_DB="${POSTGRES_DB:-hermes_cloud}"

echo "Stopping backend & hermes-agent before restore..."
docker compose -f "$APP_DIR/docker-compose.yml" stop backend hermes-agent

echo "Restoring PostgreSQL database '$PG_DB' from $PG_DUMP_FILE..."
docker compose -f "$APP_DIR/docker-compose.yml" exec -T postgres \
  psql -U "$PG_USER" -d postgres -c "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = '$PG_DB' AND pid <> pg_backend_pid();"
docker compose -f "$APP_DIR/docker-compose.yml" exec -T postgres \
  psql -U "$PG_USER" -d postgres -c "DROP DATABASE IF EXISTS $PG_DB;"
docker compose -f "$APP_DIR/docker-compose.yml" exec -T postgres \
  psql -U "$PG_USER" -d postgres -c "CREATE DATABASE $PG_DB OWNER $PG_USER;"

gunzip -c "$PG_DUMP_FILE" | docker compose -f "$APP_DIR/docker-compose.yml" exec -T postgres \
  psql -U "$PG_USER" -d "$PG_DB"

if [ -n "$HERMES_TAR_FILE" ]; then
  if [ ! -f "$HERMES_TAR_FILE" ]; then
    echo "ERROR: Hermes archive not found: $HERMES_TAR_FILE"
    exit 1
  fi
  echo "Restoring Hermes native data from $HERMES_TAR_FILE..."
  rm -rf "$APP_DIR/data/hermes.bak"
  if [ -d "$APP_DIR/data/hermes" ]; then
    mv "$APP_DIR/data/hermes" "$APP_DIR/data/hermes.bak"
  fi
  tar -xzf "$HERMES_TAR_FILE" -C "$APP_DIR/data"
  sudo chown -R 10000:10000 "$APP_DIR/data/hermes"
fi

echo "Starting services..."
docker compose -f "$APP_DIR/docker-compose.yml" up -d
echo "Restore completed successfully."
