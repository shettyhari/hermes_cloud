# Telegram Bot Integration Setup

Hermes Cloud uses the official **Telegram Bot API** via HTTPS webhooks.

---

## 1. Create Your Bot
1. Open `@BotFather` in Telegram and run `/newbot`.
2. Copy the Bot Token (`123456:ABC-DEF...`).

## 2. Configure `.env` on Lightsail
```env
TELEGRAM_ENABLED=true
TELEGRAM_BOT_TOKEN=<your-bot-token>
TELEGRAM_WEBHOOK_SECRET=<generate-random-32-char-secret>
```
Restart backend:
```bash
docker compose up -d backend
```

## 3. Register the Webhook
In the Dashboard, go to **Integrations -> telegram_bot_api -> Set Webhook** (or call `POST /api/integrations/telegram/set-webhook`).
This registers `https://<YOUR_DOMAIN>/api/webhooks/telegram` with your `TELEGRAM_WEBHOOK_SECRET`.

## 4. User Authorization Workflow
1. Send a message to your bot on Telegram.
2. Unrecognized Telegram user IDs are blocked from Hermes and queued in **Settings -> Channel Access Approval Queue**.
3. Click **Approve** in the dashboard. Subsequent messages from your Telegram ID will route directly to Hermes in an isolated session.
