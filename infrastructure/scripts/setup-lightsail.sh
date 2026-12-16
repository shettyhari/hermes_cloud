#!/usr/bin/env bash
# =============================================================================
# Hermes Cloud - AWS Lightsail Ubuntu 24.04 LTS Server Setup Script
# Run as a sudo-capable user on a FRESH AWS Lightsail instance.
# =============================================================================
set -euo pipefail

APP_DIR="/opt/hermes-cloud"
BACKUP_DIR="/opt/hermes-backups"
HERMES_UID=10000
HERMES_GID=10000

echo "[1/8] Updating system packages..."
sudo apt-get update -y
sudo DEBIAN_FRONTEND=noninteractive apt-get upgrade -y
sudo apt-get install -y \
  apt-transport-https \
  ca-certificates \
  curl \
  gnupg \
  lsb-release \
  ufw \
  fail2ban \
  jq \
  htop \
  unzip \
  unattended-upgrades

echo "[2/8] Installing Docker Engine & Docker Compose v2..."
if ! command -v docker >/dev/null 2>&1; then
  sudo install -m 0755 -d /etc/apt/keyrings
  curl -fsSL https://download.docker.com/linux/ubuntu/gpg | sudo gpg --dearmor -o /etc/apt/keyrings/docker.gpg
  sudo chmod a+r /etc/apt/keyrings/docker.gpg
  echo \
    "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/ubuntu \
    $(. /etc/os-release && echo "$VERSION_CODENAME") stable" | \
    sudo tee /etc/apt/sources.list.d/docker.list >/dev/null
  sudo apt-get update -y
  sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
  sudo usermod -aG docker "$USER"
fi

sudo systemctl enable docker
sudo systemctl start docker

echo "[3/8] Configuring UFW Firewall (Ports 22, 80, 443 ONLY)..."
sudo ufw default deny incoming
sudo ufw default allow outgoing
sudo ufw limit 22/tcp comment 'SSH rate-limited'
sudo ufw allow 80/tcp comment 'HTTP (Caddy redirect)'
sudo ufw allow 443/tcp comment 'HTTPS (Caddy TLS)'
sudo ufw --force enable
sudo ufw status verbose

echo "[4/8] Hardening SSH & Fail2Ban..."
sudo tee /etc/ssh/sshd_config.d/99-hermes-hardening.conf >/dev/null <<'EOF'
PermitRootLogin no
PasswordAuthentication no
PubkeyAuthentication yes
PermitEmptyPasswords no
X11Forwarding no
MaxAuthTries 4
ClientAliveInterval 300
ClientAliveCountMax 2
EOF
sudo systemctl reload ssh || sudo systemctl reload sshd

sudo systemctl enable fail2ban
sudo systemctl start fail2ban

echo "[5/8] Creating application & persistent data directories..."
sudo mkdir -p "$APP_DIR"/{data/postgres,data/hermes,data/caddy/data,data/caddy/config,logs}
sudo mkdir -p "$BACKUP_DIR"/{postgres,hermes}
sudo chown -R "$USER":"$USER" "$APP_DIR" "$BACKUP_DIR"
# Hermes container runs as UID/GID 10000
sudo chown -R "$HERMES_UID":"$HERMES_GID" "$APP_DIR/data/hermes"
chmod 750 "$APP_DIR" "$BACKUP_DIR"

echo "[6/8] Configuring swap (2 GB safety buffer for 4 GB instances)..."
if [ ! -f /swapfile ]; then
  sudo fallocate -l 2G /swapfile
  sudo chmod 600 /swapfile
  sudo mkswap /swapfile
  sudo swapon /swapfile
  echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab >/dev/null
fi

echo "[7/8] Configuring logrotate for Hermes Cloud logs..."
sudo tee /etc/logrotate.d/hermes-cloud >/dev/null <<EOF
$APP_DIR/logs/*.log {
    daily
    rotate 14
    compress
    delaycompress
    missingok
    notifempty
    copytruncate
}
EOF

echo "[8/8] Setup complete!"
echo "Next steps:"
echo "  1. Log out and log back in (or run 'newgrp docker') so docker group applies."
echo "  2. Copy project files to $APP_DIR"
echo "  3. Create $APP_DIR/.env from .env.example and set secure secrets (chmod 600 .env)"
echo "  4. Install systemd service: sudo cp infrastructure/systemd/hermes-cloud.service /etc/systemd/system/"
echo "  5. Start stack: docker compose up -d"
