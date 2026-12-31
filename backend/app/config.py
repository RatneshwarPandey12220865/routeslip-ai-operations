from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="ROUTESLIP_", extra="ignore")

    environment: Literal["development", "test", "production"] = "development"
    database_url: str = "sqlite:///./routeslip.db"
    # LangGraph checkpoints. Defaults to the main database on Postgres and a side file on SQLite.
    checkpoint_url: str | None = None

    jwt_secret: str = "development-only-secret-change-me-now"
    session_hours: int = 12

    # "inline" runs workflows on a thread pool in the API process, "sync" runs them in the
    # request (tests), "celery" hands them to a worker through Redis.
    queue: Literal["inline", "sync", "celery"] = "inline"
    redis_url: str = "redis://localhost:6379/0"

    # "auto" uses Claude when a credential is present and the offline model otherwise.
    llm_provider: Literal["auto", "claude", "offline"] = "auto"
    claude_model: str = "claude-opus-5-6"
    claude_effort: Literal["low", "medium", "high"] = "low"

    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_username: str | None = None
    smtp_password: str | None = None
    smtp_from: str = "operations@example.com"

    def check_production(self) -> None:
        if self.environment == "production" and self.jwt_secret.startswith("development-only"):
            raise RuntimeError("Set ROUTESLIP_JWT_SECRET before running in production")


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.check_production()
    return settings
