from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
import os
from pydantic import BaseModel

load_dotenv()

_project_root = Path(__file__).resolve().parent.parent
_default_auth_db = _project_root / "data" / "auth.db"


class Settings(BaseModel):
    mode: str = os.getenv("MODE", "zai")
    auth_db_path: str = os.getenv("AUTH_DB_PATH", str(_default_auth_db))
    telegram_bot_token: str = os.getenv("TELEGRAM_BOT_TOKEN", "")
    telegram_chat_id: str = os.getenv("TELEGRAM_CHAT_ID", "")
    whatsapp_phone_id: str = os.getenv("WHATSAPP_PHONE_ID", "")
    whatsapp_token: str = os.getenv("WHATSAPP_TOKEN", "")

    zai_api_key: str = os.getenv("ZAI_API_KEY", "")
    zai_base_url: str = os.getenv("ZAI_BASE_URL", "https://api.z.ai/v1")
    zai_model: str = os.getenv("ZAI_MODEL", "glm-4.5-air")

    flock_api_key: str = os.getenv("FLOCK_API_KEY", "")
    flock_base_url: str = os.getenv("FLOCK_BASE_URL", "https://api.flock.io/v1")
    flock_model: str = os.getenv("FLOCK_MODEL", "qwen3-30b-a3b-instruct-2507")

    use_llm_state_inference: bool = os.getenv("USE_LLM_STATE_INFERENCE", "true").lower() in ("true", "1", "yes")
    mock_data_source: Literal["generator", "legacy"] = os.getenv("MOCK_DATA_SOURCE", "generator")
    health_stats_path: str | None = os.getenv("HEALTH_STATS_PATH")


settings = Settings()