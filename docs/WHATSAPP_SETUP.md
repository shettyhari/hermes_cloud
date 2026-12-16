# WhatsApp Business Cloud API Setup

Hermes Cloud uses the official **Meta WhatsApp Business Cloud API** (Graph API v21.0). Unofficial WhatsApp Web libraries are never used.

---

## 1. Meta Developer App Setup
1. Create an app at [developers.facebook.com](https://developers.facebook.com/) and add the **WhatsApp** product.
2. Collect:
   - **WhatsApp Business Account ID**
   - **Phone Number ID**
   - **Permanent System User Access Token**
   - **App Secret** (for `X-Hub-Signature-256` verification)

## 2. Configure `.env` on Lightsail
```env
WHATSAPP_ENABLED=true
WHATSAPP_BUSINESS_ACCOUNT_ID=<waba-id>
WHATSAPP_PHONE_NUMBER_ID=<phone-number-id>
WHATSAPP_ACCESS_TOKEN=<permanent-access-token>
WHATSAPP_APP_SECRET=<meta-app-secret>
WHATSAPP_VERIFY_TOKEN=<your-custom-verify-token>
```
Restart backend:
```bash
docker compose up -d backend
```

## 3. Configure Meta Webhook
In Meta App Dashboard -> **WhatsApp -> Configuration**:
- **Callback URL:** `https://<YOUR_DOMAIN>/api/webhooks/whatsapp`
- **Verify Token:** `<your-custom-verify-token>`
- Subscribe to the `messages` webhook field.

## 4. Sender Authorization
New WhatsApp phone numbers are queued in **Settings -> Channel Access Approval Queue** until approved by an Admin.
