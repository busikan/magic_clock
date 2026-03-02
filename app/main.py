import asyncio
from datetime import datetime

from fastapi import FastAPI, WebSocket, WebSocketDisconnect

from app.config import settings
from app.core.publisher import WebSocketHub,TelegramPublisher
from app.core.state_manager import StateManager
from app.core.mock_data import generate_mock_signal

app = FastAPI(title="RoomieHarmony")

ws_hub = WebSocketHub()
tg_pub = TelegramPublisher(settings.telegram_bot_token)
manager = StateManager(settings.mode, ws_hub, tg_pub)

@app.get("/health")
def health():
    return {"ok": True, "mode": settings.mode}

@app.websocket("/ws/state")
async def ws_state(ws: WebSocket):
    await ws_hub.connect(ws)
    try:
        while True:
            _ = await ws.receive_text()
            await ws.send_json({"type": "pong"})
    except WebSocketDisconnect:
        ws_hub.disconnect(ws)

@app.on_event("startup")
async def startup():
    async def mock_loop():
        while True:
            now = datetime.now().astimezone()
            sig = generate_mock_signal(now)
            await manager.handle_signal(sig)
            await asyncio.sleep(2)

    asyncio.create_task(mock_loop())