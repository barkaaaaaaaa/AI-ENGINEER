import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()


@dataclass
class Settings:
    openai_api_key: str = os.getenv("OPENAI_API_KEY", "")
    database_url: str = os.getenv("DATABASE_URL", "sqlite:///./chat.db")
    default_model: str = os.getenv("DEFAULT_MODEL", "gpt-4o-mini")


settings = Settings()
