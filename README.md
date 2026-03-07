# RoomieHarmony (magic_clock)

A backend and web app for **shared living coordination**: infer people’s states (e.g. sleeping, focused, exercising), judge what that means for others in the space, and trigger actions (suggestions, notifications) so roommates, family, or teams can coordinate without unnecessary disturbance.

- **Backend:** FastAPI, SQLite (auth + groups), WebSocket for real-time state.
- **Frontend:** Static HTML/JS (auth, group management, dashboard, shared “Harmony Clock” view).
- **AI:** Lightweight 3-stage agent chain (reasoning → coordination → action) with optional Z.AI (GLM) for social coordination.

---

## AI integration: lightweight 3-stage agent chain

The system uses a **lightweight 3-stage AI agent chain**. Each stage has a single responsibility:

### 1. Reasoning agent (state understanding)

This layer answers **“What is happening?”**  
It turns raw sensor-like signals or state inputs (e.g. *Focused*, *Relaxing*, *Sleeping*) into a clear picture of the person’s current state. It can use:

- **Rule-based inference** from fitness/wearable-style data (heart rate, steps, location).
- **Optional LLM-based inference** (Z.AI) when richer context is available.
- **Memory** of recent history to form a structured **context** (e.g. “has been in this state for X minutes”).

Output: a stable state plus a reasoning context (member, state, history summary, environment) that the next stage can use.

### 2. Coordination agent (social judgment)

This layer answers **“What does this mean for others?”**  
It takes the reasoning context and uses **Z.AI (GLM)** to decide the **social impact** and **coordination needs** in a shared space (roommates, family, team). It returns:

- A short **situation** description.
- **Disturbance level** (low / medium / high).
- A **coordination goal** (e.g. reduce interruption).
- A **policy**: e.g. `quiet_mode`, `delay_contact`, `ok_to_contact`, `normal_mode`.

If no API key is set, the backend falls back to rule-based policies derived from the state (e.g. Sleeping/Focused → quiet_mode).

### 3. Action agent (execution)

This layer answers **“What should the system do?”**  
It turns the coordination result into **concrete actions** and executes them, for example:

- **Suggestions** shown in the UI (e.g. “Keep quiet”, “Contact later”).
- **Notifications** to roommates via **WebSocket** (real-time dashboard).
- **Important alerts** via **Telegram** (e.g. after someone has been in “Sleeping” for a sustained period), with rate limiting to avoid spam.

So: **Reasoning** → **Coordination** → **Action**, with a single responsibility per stage and optional LLM only in the coordination step.

---

## Tech stack

- **Python 3.10+**
- **FastAPI** + **Uvicorn**
- **SQLite** (one DB for auth and groups; path configurable via `AUTH_DB_PATH`)
- **WebSocket** for live state updates to the dashboard
- **Z.AI (GLM)** for the coordination agent (optional; fallback policies if no key)
- **Telegram** for important notifications (optional)

---

## Quick start

1. **Install dependencies**

   ```bash
   pip install -r requirements.txt
   ```

2. **Configure environment**

   Copy `.env.example` to `.env` (or create `.env`) and set at least:

   - `AUTH_DB_PATH` – optional; default is `data/auth.db` under the project root.
   - `ZAI_API_KEY`, `ZAI_BASE_URL`, `ZAI_MODEL` – optional; used for the Coordination Agent. If unset, rule-based policies are used.
   - `TELEGRAM_BOT_TOKEN` – optional; for Telegram notifications.

3. **Run the backend**

   From the `magic_clock` directory:

   ```bash
   python -m uvicorn app.main:app --host 127.0.0.1 --port 8001
   ```

4. **Open the web UI**

   Serve the `web/` folder (e.g. with any static file server or by opening the HTML files). The frontend expects the API at `http://127.0.0.1:8001`.

---

## Main features

- **Auth:** Register / log in; sessions and users stored in SQLite.
- **Groups:** Create groups (scenario: Roommates / Family / Dorm), invite by 6-digit code, join/leave. Group data is stored in SQLite and survives restarts; the runtime restores mock loops for existing groups on startup.
- **Dashboard:** Per-group member states and AI suggestions, updated in real time over WebSocket.
- **Harmony Clock:** Shared clock view where each member’s pointer reflects their current state (Sleeping, Focused, Exercising, Commuting, Relaxing, Busy).
- **Telegram:** Optional important alerts (e.g. sustained “Sleeping”) with cooldowns to avoid repeated messages.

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
│       ├── state_inference.py   # Optional LLM state inference
│       ├── coordination_agent.py # Z.AI coordination (policy, situation)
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
| `ZAI_API_KEY` | Z.AI API key for Coordination Agent |
| `ZAI_BASE_URL` | Z.AI API base URL |
| `ZAI_MODEL` | Model name (e.g. `glm-4.5-air`) |
| `TELEGRAM_BOT_TOKEN` | Telegram bot token for notifications |
| `MODE` | Backend mode (e.g. `zai`) |
| `USE_LLM_STATE_INFERENCE` | Use LLM for state inference (default: true) |
| `MOCK_DATA_SOURCE` | `generator` or `legacy` for mock health data |
| `HEALTH_STATS_PATH` | Optional path to pre-generated health/track JSON |

---

## License

See repository or project root for license information.
