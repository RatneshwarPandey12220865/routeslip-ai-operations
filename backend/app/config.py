import os
from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=("../.env", ".env"),  # the same file Docker Compose reads, or one in backend/
        env_prefix="ROUTESLIP_",
        env_ignore_empty=True,
        extra="ignore",
    )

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

    # "auto" takes DeepSeek when its key is set, then Claude when it has a credential, and
    # the offline model otherwise.
    llm_provider: Literal["auto", "deepseek", "claude", "offline"] = "auto"
    deepseek_api_key: SecretStr = Field(SecretStr(""), validation_alias="DEEPSEEK_API_KEY")
    deepseek_model: str = "deepseek-flash"
    deepseek_effort: Literal["none", "low", "high", "max"] = "low"
    claude_model: str = "claude-opus-5-6"
    claude_effort: Literal["low", "medium", "high"] = "low"

    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_username: str | None = None
    smtp_password: str | None = None
    smtp_from: str = "operations@example.com"

    @property
    def provider(self) -> str:
        if self.llm_provider != "auto":
            return self.llm_provider
        if self.deepseek_api_key:
            return "deepseek"
        if os.getenv("ANTHROPIC_API_KEY") or os.getenv("ANTHROPIC_AUTH_TOKEN"):
            return "claude"
        return "offline"

    def check_production(self) -> None:
        if self.environment == "production" and self.jwt_secret.startswith("development-only"):
            raise RuntimeError("Set ROUTESLIP_JWT_SECRET before running in production")


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.check_production()
    return settings
