"""Application configuration via environment variables (pydantic-settings)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_DB_PATH = Path(__file__).resolve().parents[3] / "data" / "pricing.db"


class Settings(BaseSettings):
    """Central settings object populated from environment / .env."""

    model_config = SettingsConfigDict(
        env_prefix="LLM_PRICING_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Database
    database_url: str = f"sqlite:///{DEFAULT_DB_PATH}"

    # Logging
    log_level: str = "INFO"
    log_file: str = ""

    # HTTP (collection)
    http_timeout: float = 30.0
    user_agent: str = "llm-pricing-tracker/0.1.0"

    # Alerts
    webhook_url: str = ""
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    email_from: str = ""
    email_to: str = ""
    github_token: str = ""
    github_repo: str = ""

    # Benchmarks
    benchmark_timeout: float = 30.0

    @property
    def database_prefix(self) -> str:
        return self.database_url.split(":", 1)[0]


@lru_cache
def get_settings() -> Settings:
    return Settings()
