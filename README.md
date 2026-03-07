# RoomieHarmony (magic_clock)

A backend and web app for **shared living coordination**: infer people’s states (e.g. sleeping, focused, exercising), judge what that means for others in the space, and trigger actions (suggestions, notifications) so roommates, family, or teams can coordinate without unnecessary disturbance.

**FLock Track compliance:** This project is built for the FLock Track requirements: **OpenClaw** agent framework, **FLock API** for open-source model inference, **open-source models only** when using `MODE=flock`, and **multi-channel deployment** (Telegram and WhatsApp). It delivers SDG-aligned impact (e.g. wellbeing, sustainable communities) through agentic AI that coordinates shared living spaces.

- **Backend:** FastAPI, SQLite (auth + groups), WebSocket for real-time state.
- **Frontend:** Static HTML/JS (auth, group management, dashboard, shared “Harmony Clock” view).
- **AI:** Lightweight 3-stage agent chain (reasoning → coordination → action) with **FLock API** (open-source models) and **OpenClawFLockAdapter** when `MODE=flock`; optional Z.AI when `MODE=zai`.
- **Channels:** WebSocket (dashboard), Telegram, and WhatsApp for notifications.

---

## AI integration: lightweight 3-stage agent chain

The system uses a **lightweight 3-stage AI agent chain**. Each stage has a single responsibility:

### 1. Reasoning agent (state understanding)

This layer answers **“What is happening?”**  
It turns raw sensor-like signals or state inputs (e.g. *Focused*, *Relaxing*, *Sleeping*) into a clear picture of the person’s current state. It can use:

- **Rule-based inference** from fitness/wearable-style data (heart rate, steps, location).
- **Optional LLM-based inference** (Z.AI when `MODE=zai`, or FLock when `MODE=flock`) when richer context is available.
- **Memory** of recent history to form a structured **context** (e.g. “has been in this state for X minutes”).

Output: a stable state plus a reasoning context (member, state, history summary, environment) that the next stage can use.

### 2. Coordination agent (social judgment)

This layer answers **“What does this mean for others?”**  
It takes the reasoning context and uses an LLM to decide the **social impact** and **coordination needs** in a shared space (roommates, family, team). When `MODE=zai` it uses **Z.AI (GLM)**; when `MODE=flock` it uses the **FLock API** (OpenAI-compatible). It returns:

- A short **situation** description.
- **Disturbance level** (low / medium / high).
- A **coordination goal** (e.g. reduce interruption).
- A **policy**: e.g. `quiet_mode`, `delay_contact`, `ok_to_contact`, `normal_mode`.

If no API key is set (Z.AI key for `zai` mode, FLock key for `flock` mode), the backend falls back to rule-based policies derived from the state (e.g. Sleeping/Focused → quiet_mode). The **OpenClawFLockAdapter** implements the FLock path and is used when `MODE=flock`.

### 3. Action agent (execution)

This layer answers **“What should the system do?”**  
It turns the coordination result into **concrete actions** and executes them, for example:

- **Suggestions** shown in the UI (e.g. “Keep quiet”, “Contact later”).
- **Notifications** to roommates via **WebSocket** (real-time dashboard).
- **Important alerts** via **Telegram** (e.g. after someone has been in “Sleeping” for a sustained period), with rate limiting to avoid spam.

So: **Reasoning** → **Coordination** → **Action**, with a single responsibility per stage and optional LLM only in the coordination step.

**Open-source models (FLock Track):** When `MODE=flock`, all LLM inference (coordination and optional state inference) uses the **FLock API** with open-source models only (e.g. `qwen3-30b-a3b-instruct-2507`). No proprietary models are used in the flock path.

**SDG alignment:** The solution supports UN Sustainable Development Goals (e.g. SDG 3 Good Health and Well-being, inclusive and sustainable communities) by enabling measurable real-world impact: reduced conflict in shared spaces, better sleep and focus, and coordinated communication.

---

## Tech stack

- **Python 3.10+**
- **FastAPI** + **Uvicorn**
- **SQLite** (one DB for auth and groups; path configurable via `AUTH_DB_PATH`)
- **WebSocket** for live state updates to the dashboard
- **FLock API** (recommended for FLock Track: open-source models only) or **Z.AI** for the coordination agent; set `MODE=flock` and `FLOCK_API_KEY` for track compliance.
- **Multi-channel:** **Telegram** and **WhatsApp** for important notifications (optional; configure respective tokens).

---

## Quick start

1. **Install dependencies**

   ```bash
   pip install -r requirements.txt
   ```

2. **Configure environment**

   Copy `.env.example` to `.env` (or create `.env`) and set at least:

   - `AUTH_DB_PATH` – optional; default is `data/auth.db` under the project root.
   - `MODE` – `zai` (default) or `flock`; chooses which LLM backend is used for coordination (and optionally state inference).
   - For Z.AI: `ZAI_API_KEY`, `ZAI_BASE_URL`, `ZAI_MODEL` – optional when `MODE=zai`.
   - For FLock: `FLOCK_API_KEY`, `FLOCK_BASE_URL`, `FLOCK_MODEL` – optional when `MODE=flock`. The OpenClawFLockAdapter uses FLock when mode is `flock`.
   - `TELEGRAM_BOT_TOKEN` – optional; for Telegram notifications.
   - `WHATSAPP_*` – optional; for WhatsApp channel (see Environment variables).

3. **Run the backend**

   From the `magic_clock` directory:

   ```bash
   python -m uvicorn app.main:app --host 127.0.0.1 --port 8001
   ```

4. **Open the web UI**

   Serve the `web/` folder (e.g. with any static file server or by opening the HTML files). The frontend expects the API at `http://127.0.0.1:8001`.

---

## Testing

### Backend and API

1. From the `magic_clock` directory, start the server:
   ```bash
   python -m uvicorn app.main:app --host 127.0.0.1 --port 8001
   ```
2. Check health: open `http://127.0.0.1:8001/health` in a browser (should return `{"ok": true, "mode": "zai"}` or `"mode": "flock"`).
3. Test auth: use the web UI to register and log in, or call `POST http://127.0.0.1:8001/auth/register` and `POST http://127.0.0.1:8001/auth/login` with JSON body `{"username": "...", "password": "...", "display_name": "..."}`.
4. Run the test suite (if present): `pytest tests/` from the project root.

### Telegram alerts

1. Set `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` in `.env` (see [docs/CHANGES_AND_TELEGRAM_TODO.md](docs/CHANGES_AND_TELEGRAM_TODO.md) for how to get the token and chat ID).
2. **Quick test (one message):** From `magic_clock`, run:
   ```bash
   python -c "
   import asyncio
   from dotenv import load_dotenv; load_dotenv()
   from app.config import settings
   from app.core.publisher import TelegramPublisher
   async def run():
       p = TelegramPublisher(settings.telegram_bot_token, settings.telegram_chat_id)
       await p.maybe_send('Test from RoomieHarmony – Telegram is working.')
   asyncio.run(run())
   "
   ```
   You should receive the message in the Telegram chat or group.
3. **Full flow (app-triggered alert):** Start the backend and leave it running. The mock data loop will eventually emit a “Sleeping” state. A Telegram alert is sent only when that state has been stable for **20 minutes** and at least **1 hour** has passed since the last alert. To test sooner, you can temporarily reduce `sleep_notify_min_seconds` in `app/core/state_manager.py` (e.g. to `60` for 1 minute) and restart the server.

---

## Main features

- **Auth:** Register / log in; sessions and users stored in SQLite.
- **Groups:** Create groups (scenario: Roommates / Family / Dorm), invite by 6-digit code, join/leave. Group data is stored in SQLite and survives restarts; the runtime restores mock loops for existing groups on startup.
- **Dashboard:** Per-group member states and AI suggestions, updated in real time over WebSocket.
- **Harmony Clock:** Shared clock view where each member’s pointer reflects their current state (Sleeping, Focused, Exercising, Commuting, Relaxing, Busy).
- **Multi-channel alerts:** Optional important alerts (e.g. sustained “Sleeping”) via **Telegram** and **WhatsApp**, with cooldowns to avoid repeated messages.

---

## Project structure (high level)

```
magic_clock/
├── app/
│   ├── main.py              # FastAPI app, WebSocket, startup (DB init, restore groups)
│   ├── config.py            # Settings from env
│   ├── auth_api.py          # Register, login, me, logout
│   ├── auth_db.py           # SQLite: users, sessions
│   ├── group_api.py         # Create/join/leave/get group
│   ├── group_db.py          # SQLite: groups, group_members
│   ├── core/
│   │   ├── state_manager.py # 3-stage chain orchestration, Telegram policy
│   │   ├── rule_engine.py   # Rule-based state inference
│   │   ├── schemas.py       # Signal, State, StableState, ActionPlan, etc.
│   │   ├── debounce.py      # State stabilization
│   │   ├── memory.py        # History for reasoning context
│   │   ├── publisher.py    # WebSocket + Telegram
│   │   └── ...
│   └── agents/
│       ├── state_inference.py   # Optional LLM state inference (Z.AI or FLock by mode)
│       ├── coordination_agent.py # Coordination: Z.AI or FLock (dispatch by mode)
│       ├── openclaw_flock.py    # OpenClawFLockAdapter: FLock-backed ActionPlan
│       └── action_agent.py      # Turn policy into messages/actions
├── web/                     # Static frontend (auth, groups, dashboard, clock)
├── tests/
├── requirements.txt
└── README.md
```

---

## Environment variables

| Variable | Purpose |
|----------|--------|
| `AUTH_DB_PATH` | SQLite path for auth and groups (default: `data/auth.db`) |
| `MODE` | `zai` or `flock`; selects coordination (and optional state inference) backend |
| `ZAI_API_KEY` | Z.AI API key for Coordination Agent when `MODE=zai` |
| `ZAI_BASE_URL` | Z.AI API base URL |
| `ZAI_MODEL` | Z.AI model name (e.g. `glm-4.5-air`) |
| `FLOCK_API_KEY` | FLock API key when `MODE=flock` (OpenClawFLockAdapter / coordination) |
| `FLOCK_BASE_URL` | FLock API base URL (default: `https://api.flock.io/v1`) |
| `FLOCK_MODEL` | FLock model ID (e.g. `qwen3-30b-a3b-instruct-2507`) |
| `TELEGRAM_BOT_TOKEN` | Telegram bot token for notifications |
| `TELEGRAM_CHAT_ID` | Chat or group ID where alerts are sent (required for Telegram alerts) |
| `WHATSAPP_PHONE_ID` / `WHATSAPP_TOKEN` | Optional; for WhatsApp Business API (stub supported for multi-channel) |
| `USE_LLM_STATE_INFERENCE` | Use LLM for state inference (default: true) |
| `MOCK_DATA_SOURCE` | `generator` or `legacy` for mock health data |
| `HEALTH_STATS_PATH` | Optional path to pre-generated health/track JSON |

---

## License

See repository or project root for license information.
