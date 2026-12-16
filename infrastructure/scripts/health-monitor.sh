#!/usr/bin/env bash
# =============================================================================
# Hermes Cloud - Health & Resource Monitor Script
# Run via cron every 5 minutes to log health and trigger auto-recovery if needed.
# =============================================================================
set -euo pipefail

APP_DIR="${APP_DIR:-/opt/hermes-cloud}"
LOG_FILE="$APP_DIR/logs/health-monitor.log"
TIMESTAMP="$(date -u +%Y-%m-%dT%H:%M:%SZ)"

mkdir -p "$(dirname "$LOG_FILE")"

check_container() {
  local service="$1"
  local status
  status="$(docker compose -f "$APP_DIR/docker-compose.yml" ps --format json "$service" 2>/dev/null | jq -r '.[0].Health // .[0].State // "unknown"' 2>/dev/null || echo "unknown")"
  echo "$status"
}

BACKEND_STATUS="$(check_container backend)"
HERMES_STATUS="$(check_container hermes-agent)"
PG_STATUS="$(check_container postgres)"
DISK_PCT="$(df -P "$APP_DIR" | awk 'NR==2 {gsub("%",""); print $5}')"

echo "[$TIMESTAMP] pg=$PG_STATUS hermes=$HERMES_STATUS backend=$BACKEND_STATUS disk=${DISK_PCT}%" >> "$LOG_FILE"

if [ "$HERMES_STATUS" = "unhealthy" ] || [ "$HERMES_STATUS" = "exited" ]; then
  echo "[$TIMESTAMP] ALERT: hermes-agent is $HERMES_STATUS — restarting..." >> "$LOG_FILE"
  docker compose -f "$APP_DIR/docker-compose.yml" restart hermes-agent >> "$LOG_FILE" 2>&1 || true
fi

if [ "$BACKEND_STATUS" = "unhealthy" ] || [ "$BACKEND_STATUS" = "exited" ]; then
  echo "[$TIMESTAMP] ALERT: backend is $BACKEND_STATUS — restarting..." >> "$LOG_FILE"
  docker compose -f "$APP_DIR/docker-compose.yml" restart backend >> "$LOG_FILE" 2>&1 || true
fi
