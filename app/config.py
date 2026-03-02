from pydantic import BaseModel
import os
from dotenv import load_dotenv

load_dotenv()

class Settings(BaseModel):
    mode: str = os.getenv("MODE", "zai")
    telegram_bot_token: str = os.getenv("TELEGRAM_BOT_TOKEN", "")

    zai_api_key: str = os.getenv("ZAI_API_KEY", "")
    zai_base_url: str = os.getenv("ZAI_BASE_URL", "https://api.z.ai/v1")
    zai_model: str = os.getenv("ZAI_MODEL", "glm-4.5-air")

settings = Settings()