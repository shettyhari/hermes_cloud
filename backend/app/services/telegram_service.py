import asyncio
import hmac
from typing import Any, Dict, List, Optional

import httpx

from app.core.config import get_settings

settings = get_settings()


class TelegramService:
    def __init__(self) -> None:
        self.token = settings.TELEGRAM_BOT_TOKEN
        self.secret = settings.TELEGRAM_WEBHOOK_SECRET
        self.base_url = f"https://api.telegram.org/bot{self.token}" if self.token else ""

    def verify_webhook_secret(self, header_secret: Optional[str]) -> bool:
        if not self.secret:
            return False
        if not header_secret:
            return False
        return hmac.compare_digest(header_secret, self.secret)

    async def get_me(self) -> Dict[str, Any]:
        if not self.base_url:
            return {"ok": False, "error": "TELEGRAM_BOT_TOKEN not configured"}
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(f"{self.base_url}/getMe")
            return resp.json()

    async def set_webhook(self, webhook_url: str) -> Dict[str, Any]:
        if not self.base_url:
            return {"ok": False, "error": "TELEGRAM_BOT_TOKEN not configured"}
        payload: Dict[str, Any] = {
            "url": webhook_url,
            "allowed_updates": ["message", "edited_message"],
        }
        if self.secret:
            payload["secret_token"] = self.secret
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(f"{self.base_url}/setWebhook", json=payload)
            return resp.json()

    async def send_message(self, chat_id: str, text: str) -> Optional[str]:
        if not self.base_url:
            raise RuntimeError("TELEGRAM_BOT_TOKEN not configured")

        chunks = [text[i : i + 4000] for i in range(0, len(text), 4000)] or [""]
        last_msg_id: Optional[str] = None

        for chunk in chunks:
            for attempt in range(3):
                try:
                    async with httpx.AsyncClient(timeout=15.0) as client:
                        resp = await client.post(
                            f"{self.base_url}/sendMessage",
                            json={"chat_id": chat_id, "text": chunk},
                        )
                    data = resp.json()
                    if resp.status_code == 200 and data.get("ok"):
                        last_msg_id = str(data["result"]["message_id"])
                        break
                    if attempt == 2:
                        raise RuntimeError(f"Telegram sendMessage failed: {data}")
                except Exception:
                    if attempt == 2:
                        raise
                await asyncio.sleep(1.5 * (attempt + 1))

        return last_msg_id
