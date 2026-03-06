import asyncio
from datetime import datetime

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from app.auth_api import router as auth_router

from app.config import settings
from app.core.publisher import WebSocketHub,TelegramPublisher
from app.core.state_manager import StateManager
from app.core.mock_data import generate_mock_signal
from app.group_api import router as group_router
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(title="RoomieHarmony")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(auth_router)
app.include_router(group_router)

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

""""""
@app.on_event("startup")
async def startup():
    async def mock_loop():
        while True:
            now = datetime.now().astimezone()
            sig = generate_mock_signal(now)
            await manager.handle_signal(sig)
            await asyncio.sleep(2)

    asyncio.create_task(mock_loop())
""""""
@app.on_event("startup")
async def startup():
    print("App startup complete.")

@app.get("/")
def home():
    return {"ok": True, "message": "RoomieHarmony backend is running"}