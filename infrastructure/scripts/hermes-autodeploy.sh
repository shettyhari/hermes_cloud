#!/bin/bash
# Auto-deploy Hermes Cloud from GitHub (main). Runs from hermes-autodeploy.timer.
# Installed on the server as /usr/local/bin/hermes-autodeploy.sh (this file is the reference copy).
set -uo pipefail
APP=/opt/hermes-cloud
LOG=/var/log/hermes-autodeploy.log
exec 9>/tmp/hermes-autodeploy.lock
flock -n 9 || exit 0
log(){ echo "$(date "+%F %T") $*" | sudo tee -a "$LOG" >/dev/null; }

cd "$APP" || exit 1
git fetch -q origin main || { log "ERROR fetch failed"; exit 1; }
OLD=$(git rev-parse HEAD); NEW=$(git rev-parse origin/main)
[ "$OLD" = "$NEW" ] && exit 0
[ "$NEW" = "$(cat /tmp/hermes-autodeploy.failed 2>/dev/null)" ] && exit 0

log "New commit $(git log -1 --format="%h %s" "$NEW") (was ${OLD:0:7})"
CHANGED=$(git diff --name-only "$OLD" "$NEW")
git merge -q --ff-only origin/main || { log "ERROR pull failed (local changes on server?)"; exit 1; }

# Build first: if it fails, the running site is untouched.
if ! sudo docker compose build backend frontend >>/tmp/hermes-build.log 2>&1; then
  log "ERROR build failed, rolling code back to ${OLD:0:7}. See /tmp/hermes-build.log"
  git reset -q --hard "$OLD"; echo "$NEW" > /tmp/hermes-autodeploy.failed; exit 1
fi
sudo docker compose up -d --no-deps backend frontend >/dev/null 2>&1
echo "$CHANGED" | grep -q "infrastructure/caddy/" && sudo docker compose restart caddy >/dev/null 2>&1 && log "Caddy restarted"
# The control bridge runs on the host (not in Docker): restart it when its scripts change.
echo "$CHANGED" | grep -qE "infrastructure/scripts/(hermes-control-bridge|hermes_profile_helper)\.py" \
  && sudo systemctl restart hermes-control-bridge && log "Control bridge restarted"

sleep 20
SITE=$(curl -s -o /dev/null -w "%{http_code}" http://localhost)
API=$(curl -s -o /dev/null -w "%{http_code}" http://localhost/api/health)
log "Deployed ${NEW:0:7}: site=$SITE api=$API"
sudo docker image prune -f >/dev/null 2>&1
