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
        # TODO: 初始化 python-telegram-bot 并记录 chat_id
        # 一周内最稳：先实现 /status 拉取；自动推送可 Day2 再加

    async def maybe_send(self, message: str):
        if not self.enabled:
            return
        # TODO: sendMessage
        return