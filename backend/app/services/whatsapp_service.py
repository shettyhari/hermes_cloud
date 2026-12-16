import asyncio
import hashlib
import hmac
from typing import Any, Dict, Optional

import httpx

from app.core.config import get_settings

settings = get_settings()


class WhatsAppService:
    GRAPH_VERSION = "v21.0"

    def __init__(self) -> None:
        self.access_token = settings.WHATSAPP_ACCESS_TOKEN
        self.phone_number_id = settings.WHATSAPP_PHONE_NUMBER_ID
        self.app_secret = settings.WHATSAPP_APP_SECRET
        self.verify_token = settings.WHATSAPP_VERIFY_TOKEN

    def verify_challenge(self, mode: Optional[str], token: Optional[str]) -> bool:
        return mode == "subscribe" and bool(self.verify_token) and hmac.compare_digest(token or "", self.verify_token)

    def verify_signature(self, raw_body: bytes, signature_header: Optional[str]) -> bool:
        if not self.app_secret:
            return False
        if not signature_header or not signature_header.startswith("sha256="):
            return False
        expected = hmac.new(self.app_secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
        provided = signature_header.split("sha256=", 1)[1]
        return hmac.compare_digest(expected, provided)

    async def mark_read(self, message_id: str) -> None:
        if not self.access_token or not self.phone_number_id:
            return
        url = f"https://graph.facebook.com/{self.GRAPH_VERSION}/{self.phone_number_id}/messages"
        headers = {"Authorization": f"Bearer {self.access_token}", "Content-Type": "application/json"}
        payload = {"messaging_product": "whatsapp", "status": "read", "message_id": message_id}
        try:
            async with httpx.AsyncClient(timeout=8.0) as client:
                await client.post(url, headers=headers, json=payload)
        except Exception:
            pass

    async def send_message(self, to_phone: str, text: str) -> Optional[str]:
        if not self.access_token or not self.phone_number_id:
            raise RuntimeError("WhatsApp Cloud API credentials not configured")

        url = f"https://graph.facebook.com/{self.GRAPH_VERSION}/{self.phone_number_id}/messages"
        headers = {"Authorization": f"Bearer {self.access_token}", "Content-Type": "application/json"}

        chunks = [text[i : i + 4000] for i in range(0, len(text), 4000)] or [""]
        last_wamid: Optional[str] = None

        for chunk in chunks:
            payload = {
                "messaging_product": "whatsapp",
                "recipient_type": "individual",
                "to": to_phone,
                "type": "text",
                "text": {"preview_url": False, "body": chunk},
            }
            for attempt in range(3):
                try:
                    async with httpx.AsyncClient(timeout=15.0) as client:
                        resp = await client.post(url, headers=headers, json=payload)
                    data = resp.json()
                    if resp.status_code in (200, 201) and data.get("messages"):
                        last_wamid = data["messages"][0].get("id")
                        break
                    if attempt == 2:
                        raise RuntimeError(f"WhatsApp API error ({resp.status_code}): {data}")
                except Exception:
                    if attempt == 2:
                        raise
                await asyncio.sleep(1.5 * (attempt + 1))

        return last_wamid
