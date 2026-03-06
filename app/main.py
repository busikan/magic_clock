from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from app.auth_api import router as auth_router
from app.group_api import router as group_router
from app.config import settings
from app.core.publisher import TelegramPublisher
from app.realtime_state import GroupWebSocketHub, GroupStateRuntime
from app import runtime_store

app = FastAPI(title="RoomieHarmony")

# =========================
# CORS
# =========================
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# =========================
# Routers
# =========================
app.include_router(auth_router)
app.include_router(group_router)

# =========================
# Global runtime
# =========================
group_ws_hub = GroupWebSocketHub()
tg_pub = TelegramPublisher(settings.telegram_bot_token)

group_runtime = GroupStateRuntime(
    settings.mode,
    group_ws_hub,
    tg_pub
)

# 放到共享存储里，供 group_api.py 调用
runtime_store.group_ws_hub = group_ws_hub
runtime_store.group_runtime = group_runtime

# =========================
# Basic routes
# =========================
@app.get("/")
def home():
    return {"ok": True, "message": "RoomieHarmony backend is running"}

@app.get("/health")
def health():
    return {"ok": True, "mode": settings.mode}

# =========================
# Group WebSocket
# =========================
@app.websocket("/ws/group/{group_code}")
async def ws_group_state(ws: WebSocket, group_code: str):
    await group_ws_hub.connect(group_code, ws)
    try:
        while True:
            _ = await ws.receive_text()
            await ws.send_json({
                "type": "pong",
                "group_code": group_code
            })
    except WebSocketDisconnect:
        group_ws_hub.disconnect(group_code, ws)
    except Exception:
        group_ws_hub.disconnect(group_code, ws)

# =========================
# Startup
# =========================
@app.on_event("startup")
async def startup():
    print("App startup complete.")