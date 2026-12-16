# AWS Lightsail Infrastructure Setup Guide

> **Important:** Create a **completely new** AWS Lightsail instance exclusively for Hermes Cloud. Do not modify or interfere with any existing servers.

---

## 1. Recommended Instance Specifications

- **Platform:** Linux/Unix
- **Blueprint:** Ubuntu 24.04 LTS (OS Only)
- **Plan:**
  - **Minimum:** 4 GB RAM, 2 vCPUs, 80 GB SSD
  - **Recommended:** **8 GB RAM, 2 vCPUs, 160 GB SSD** (recommended if Hermes uses browser automation, heavy document parsing, or multiple concurrent sessions)
- **Networking:**
  - Attach a **Static IP** in the Lightsail console.
  - Point your domain's `A` record (e.g., `hermes.yourdomain.com`) to the Static IP.
  - In Lightsail **Networking > IPv4 Firewall**, allow **ONLY**:
    - `SSH (22)`
    - `HTTP (80)`
    - `HTTPS (443)`
  - Never open ports `5432`, `8642`, `8000`, or `3000` in Lightsail firewall.

---

## 2. Server Provisioning Commands

SSH into your new Lightsail instance:

```bash
ssh -i /path/to/lightsail-key.pem ubuntu@<YOUR_STATIC_IP>
```

Clone or upload the `hermes-cloud` project, then run the setup script:

```bash
chmod +x infrastructure/scripts/*.sh
./infrastructure/scripts/setup-lightsail.sh
newgrp docker
```

---

## 3. Configure Environment & Systemd Recovery

```bash
cp -r . /opt/hermes-cloud
cd /opt/hermes-cloud
cp .env.example .env
nano .env   # Set strong passwords, OpenAI key, domain, and secrets
chmod 600 .env
```

Enable automatic startup on reboot:

```bash
sudo cp infrastructure/systemd/hermes-cloud.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable hermes-cloud.service
sudo systemctl start hermes-cloud.service
```

---

## 4. Configure Automated Backups & Monitoring (Cron)

```bash
crontab -e
```

Add:

```cron
# Daily backup at 02:30 UTC
30 2 * * * /opt/hermes-cloud/infrastructure/scripts/backup.sh >> /opt/hermes-cloud/logs/backup.log 2>&1

# Health & auto-recovery check every 5 minutes
*/5 * * * * /opt/hermes-cloud/infrastructure/scripts/health-monitor.sh
```

Also enable **Automatic Snapshots** in the AWS Lightsail console under your instance's **Snapshots** tab for full VM-level disaster recovery.
