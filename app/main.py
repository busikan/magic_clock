import asyncio
import json
import sys
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from app import auth_db
from app import group_db
from app.auth_api import router as auth_router
from app.config import settings
from app.core.fitness_adapter import health_record_to_signal_and_context
from app.core.publisher import TelegramPublisher, WhatsAppPublisher, WebSocketHub
from app.core.state_manager import StateManager
from app.group_api import router as group_router
from app.realtime_state import GroupWebSocketHub, GroupStateRuntime
from app import runtime_store

# Add magic_clock root for lib imports (lib lives inside magic_clock)
_project_root = Path(__file__).resolve().parent.parent
if str(_project_root) not in sys.path:
    sys.path.insert(0, str(_project_root))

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
tg_pub = TelegramPublisher(settings.telegram_bot_token, settings.telegram_chat_id)
whatsapp_pub = WhatsAppPublisher(settings.whatsapp_phone_id, settings.whatsapp_token)

group_runtime = GroupStateRuntime(
    settings.mode,
    group_ws_hub,
    tg_pub,
    whatsapp_pub,
)

# Shared store for group_api
runtime_store.group_ws_hub = group_ws_hub
runtime_store.group_runtime = group_runtime

# Mock data path: single StateManager + WebSocketHub for health-stats / generator
ws_hub = WebSocketHub()
manager = StateManager(settings.mode, ws_hub, tg_pub, whatsapp_pub)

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

# Single-state WebSocket (mock / health-stats path)
@app.websocket("/ws/state")
async def ws_state(ws: WebSocket):
    await ws_hub.connect(ws)
    try:
        while True:
            _ = await ws.receive_text()
            await ws.send_json({"type": "pong"})
    except WebSocketDisconnect:
        ws_hub.disconnect(ws)

def _get_trackpoint_iterator():
    """Yield trackpoints from generator or pre-loaded JSON."""
    if settings.health_stats_path:
        path = Path(settings.health_stats_path)
        if path.exists():
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            for pt in data.get("trackpoints", []):
                yield pt
            return
    from lib.generate_random_track import generate_trackpoints_stream
    yield from generate_trackpoints_stream(duration_minutes=60, seed=42)


# =========================
# Startup
# =========================
@app.on_event("startup")
async def startup():
    auth_db.init_db(settings.auth_db_path)
    group_db.init_db(settings.auth_db_path)
    # Restore group runtime from DB so mock loops run for existing groups after restart
    for invite_code in group_db.list_invite_codes(settings.auth_db_path):
        member_names = group_db.get_member_names(settings.auth_db_path, invite_code)
        if member_names:
            runtime_store.group_runtime.start_group_mock_loop(invite_code, member_names)
    if getattr(settings, "mock_data_source", None):
        async def mock_loop():
            if settings.mock_data_source == "legacy":
                from app.core.mock_data import generate_mock_signal
                while True:
                    now = datetime.now().astimezone()
                    sig = generate_mock_signal(now)
                    await manager.handle_signal(sig)
                    await asyncio.sleep(2)
            else:
                try:
                    track_iter = _get_trackpoint_iterator()
                except ImportError:
                    from app.core.mock_data import generate_mock_signal
                    while True:
                        now = datetime.now().astimezone()
                        sig = generate_mock_signal(now)
                        await manager.handle_signal(sig)
                        await asyncio.sleep(2)
                else:
                    while True:
                        try:
                            pt = next(track_iter)
                        except StopIteration:
                            track_iter = _get_trackpoint_iterator()
                            pt = next(track_iter)
                        sig, raw_context = health_record_to_signal_and_context(pt)
                        await manager.handle_signal(sig, raw_context=raw_context)
                        await asyncio.sleep(2)
        asyncio.create_task(mock_loop())
    print("App startup complete.")
