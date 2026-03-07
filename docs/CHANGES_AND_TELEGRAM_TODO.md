# Summary of Changes and Telegram Bot Access

## 1. Summary of All Changes (FLock Track and Multi-Channel)

### README and compliance
- **FLock Track compliance** section added: project uses OpenClaw agent framework, FLock API, open-source models only when `MODE=flock`, and multi-channel (Telegram + WhatsApp).
- **Open-source models:** Documented that with `MODE=flock`, all LLM calls use FLock API with open-source models only (no proprietary models).
- **SDG alignment:** Short section on UN Sustainable Development Goals (e.g. SDG 3, sustainable communities) and real-world impact.
- Tech stack and quick start updated to recommend `MODE=flock` and `FLOCK_API_KEY` for track compliance, and to mention Telegram + WhatsApp.

### Multi-channel (Telegram + WhatsApp)
- **Schema** (`app/core/schemas.py`): `Channel` type extended with `"whatsapp"` (in addition to `"telegram"` and `"web"`).
- **Config** (`app/config.py`): Added `whatsapp_phone_id` and `whatsapp_token` (from `WHATSAPP_PHONE_ID`, `WHATSAPP_TOKEN`).
- **Publisher** (`app/core/publisher.py`): Added `WhatsAppPublisher` class (stub: `maybe_send` does nothing until WhatsApp Business API is wired).
- **StateManager** (`app/core/state_manager.py`): Accepts optional `whatsapp_pub`. When sending important alerts (e.g. sustained “Sleeping”), it now calls both `tg_pub.maybe_send(msg)` and `whatsapp_pub.maybe_send(msg)` (multi-channel).
- **Main** (`app/main.py`): Instantiates `WhatsAppPublisher` from settings and passes it into `GroupStateRuntime` and `StateManager`.
- **GroupStateRuntime** (`app/realtime_state.py`): Accepts optional `whatsapp_pub` and passes it into each group’s `StateManager`.
- **.env.example:** Added `WHATSAPP_PHONE_ID` and `WHATSAPP_TOKEN`.

### What was already in place (unchanged)
- **Telegram flow:** `StateManager` already decides *when* to send (e.g. “Sleeping” for 20+ minutes, cooldown 1 hour) and builds the message. It calls `TelegramPublisher.maybe_send(message)`.

### Minimal Telegram send path (implemented)
- **TelegramPublisher** now sends alerts via the Telegram Bot API: it accepts `TELEGRAM_CHAT_ID` (one shared chat/group), and `maybe_send(message)` uses `httpx` to `POST` to `sendMessage`. Alerts are sent when both `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` are set in `.env`.
- **Setup (non-code):** **Part A – Your steps:** (1) In Telegram, open @BotFather, send `/newbot`, follow prompts, copy the token into `.env` as `TELEGRAM_BOT_TOKEN`. (2) Add the bot to a group or start a chat with it and send a message; open `https://api.telegram.org/botYOUR_BOT_TOKEN/getUpdates` in a browser and copy the `chat.id` from the JSON into `.env` as `TELEGRAM_CHAT_ID`. Restart the app; alerts will be sent to that chat.

---

## 2. What Still Needs to Be Done for Users to Access the Product via Telegram Bot

For users to actually **receive** notifications and optionally **interact** with the product via Telegram, the following is still required.

### 2.1 Send outbound messages (alerts) to Telegram

**Current state:** Implemented for the minimal path. `TelegramPublisher.maybe_send(message)` calls the Telegram Bot API `sendMessage` with a single `TELEGRAM_CHAT_ID` from config. For per-user or multiple chats, see Option 2 below.

**To do:**

1. **Choose a Telegram client**
   - Option A: **HTTP only** – use `httpx` (already in the project) and call Telegram Bot API directly, e.g. `POST https://api.telegram.org/bot<token>/sendMessage` with `chat_id` and `text`.
   - Option B: **python-telegram-bot** – add the dependency and use it for both sending and receiving (see 2.2).

2. **Store chat IDs**
   - The Bot API needs a `chat_id` to send a message. You must decide how to get and store it:
     - **Option 1 (simple):** One shared `chat_id` (e.g. a group or channel) in config (e.g. `TELEGRAM_CHAT_ID`). All important alerts go there. No per-user targeting.
     - **Option 2 (per-user):** Each user links their Telegram account (see 2.2). Store `user_id -> telegram_chat_id` in the DB. When sending an alert for a group/room, resolve which Telegram chat(s) to use and send only to those.

3. **Implement `TelegramPublisher.maybe_send(message)`**
   - If using Option 1: read `chat_id` from config (or a single stored value), then `POST` to `sendMessage` with that `chat_id` and `message`.
   - If using Option 2: add a method like `maybe_send_to(message, chat_id)` or `send_to_user(message, username)` that looks up `chat_id` from your DB and sends.

4. **Config**
   - For Option 1: add e.g. `TELEGRAM_CHAT_ID` to `config.py` and `.env.example`.
   - For Option 2: add a table or columns (e.g. `user_telegram_chat_id` or a `linked_telegram` table) and an API or flow to link a user to a `chat_id`.

### 2.2 Let users link their Telegram and receive bot updates (optional but recommended)

**Current state:** There is no Telegram webhook or long-polling, so the bot cannot receive messages or know users’ `chat_id`s.

**To do:**

1. **Run a Telegram bot listener**
   - Either register a **webhook** (HTTPS URL that Telegram calls on each update) and add a FastAPI route that handles `POST /telegram-webhook` (parse update, handle `/start`, etc.).
   - Or run a separate long-polling process (e.g. `python-telegram-bot` with `Application.run_polling()`) that receives updates and, for example, stores `chat_id` when a user sends `/start`.

2. **Link Telegram identity to app user**
   - When a user sends `/start` (or a custom command like `/link <token>`), either:
     - Store their `chat_id` in config/DB for a single “group room” (Option 1 above), or
     - Authenticate them (e.g. link token from the web app) and save `username -> telegram_chat_id` in the DB (Option 2 above).

3. **Optional: in-Telegram commands**
   - e.g. `/status` – show current group status or last suggestion (would require the bot to call your backend or DB).
   - e.g. `/link <code>` – link this Telegram chat to the user account that holds the code.

### 2.3 Security and environment

- **Secrets:** Keep `TELEGRAM_BOT_TOKEN` (and any `TELEGRAM_CHAT_ID`) only in `.env` / environment, never in code or repo.
- **Webhook:** If using a webhook, use HTTPS and (if required by Telegram) a dedicated path and verification.

### 2.4 Minimal path to “users get alerts in Telegram” (done)

**Implemented:**

1. `TELEGRAM_CHAT_ID` is in config and `.env.example`; one group or channel receives all alerts.
2. `TelegramPublisher.maybe_send(message)` calls Telegram Bot API `sendMessage` via httpx when both token and chat_id are set.
3. **Your steps (Part A – non-code):** Create the bot in @BotFather, get the token, then get a `chat_id` (add bot to a group or start a chat, open `https://api.telegram.org/botYOUR_BOT_TOKEN/getUpdates` and copy the `chat.id` from the JSON). Set `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` in `.env`.

After that, important alerts (e.g. sustained “Sleeping”) are sent to that Telegram chat. For per-user or in-bot interaction, implement 2.2 and 2.1 Option 2.
