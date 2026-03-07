import logging
from typing import Set
from fastapi import WebSocket
from app.core.schemas import StableState, ActionPlan
import httpx
import json

logger = logging.getLogger(__name__)

class WebSocketHub:
    def __init__(self):
        self.clients: Set[WebSocket] = set()

    async def connect(self, ws: WebSocket):
        await ws.accept()
        self.clients.add(ws)

    def disconnect(self, ws: WebSocket):
        self.clients.discard(ws)

    async def broadcast_json(self, payload: dict):
        dead = []
        for ws in self.clients:
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect(ws)

class TelegramPublisher:
    def __init__(self, bot_token: str, chat_id: str = ""):
        self.bot_token = bot_token
        self.chat_id = (chat_id or "").strip()
        self.enabled = bool(bot_token and self.chat_id)

    async def maybe_send(self, message: str):
        if not self.enabled or not (message or "").strip():
            return
        msg = (message or "").strip()
        print(f"[Telegram] Sending: {msg[:80]}{'...' if len(msg) > 80 else ''}")
        url = f"https://api.telegram.org/bot{self.bot_token}/sendMessage"
        payload = {"chat_id": self.chat_id, "text": message}
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                resp = await client.post(url, json=payload)
                if resp.status_code == 200:
                    print("[Telegram] Message sent successfully.")
                else:
                    logger.warning("Telegram sendMessage failed: %s %s", resp.status_code, resp.text)
                    print(f"[Telegram] Send failed: {resp.status_code} {resp.text[:100]}")
        except Exception as e:
            logger.warning("Telegram sendMessage error: %s", e)
            print(f"[Telegram] Error: {e}")


class WhatsAppPublisher:
    """Multi-channel: WhatsApp. Stub for FLock Track (WhatsApp + Telegram)."""
    def __init__(self, phone_id: str = "", token: str = ""):
        self.phone_id = phone_id
        self.token = token
        self.enabled = bool(phone_id and token)

    async def maybe_send(self, message: str):
        if not self.enabled:
            return
        # TODO: WhatsApp Business API send message
        return