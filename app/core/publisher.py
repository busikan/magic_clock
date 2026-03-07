from typing import Set
from fastapi import WebSocket
from app.core.schemas import StableState, ActionPlan
import json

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
    def __init__(self, bot_token: str):
        self.bot_token = bot_token
        self.enabled = bool(bot_token)
        # TODO: init python-telegram-bot and store chat_id
        # For now: implement /status fetch first; auto push can be added later

    async def maybe_send(self, message: str):
        if not self.enabled:
            return
        # TODO: sendMessage
        return