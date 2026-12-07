from pathlib import Path
from pydantic import Field

from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    database_url: str
    secret_key: str = "development-only-change-me"
    enable_api_docs: bool = False
    cancellation_notice_minutes: int = Field(default=0, ge=0)
    waitlist_offer_minutes: int = Field(default=60, gt=0)
    student_discount_percent: float = Field(default=0, ge=0, le=100)
    cors_origins: list[str] = Field(default_factory=lambda: [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ])

    model_config = SettingsConfigDict(
        env_file=(PROJECT_ROOT / ".env", ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
