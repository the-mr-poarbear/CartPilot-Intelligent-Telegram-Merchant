from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Environment-backed application configuration.

    Supports existing OpenRouter-style environment variable names:
    LLM_API_KEY, LLM_MODEL, LLM_PROVIDER_URL, OWNER_TELEGRAM_ID.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Application
    app_name: str = "CartPilot"
    app_env: Literal["development", "production", "testing"] = "development"
    debug: bool = False
    log_level: str = "INFO"

    # Database
    database_url: str = "postgresql+asyncpg://cartpilot:cartpilot@localhost:5432/cartpilot"

    # Telegram
    telegram_bot_token: str = ""
    telegram_mode: Literal["polling", "webhook"] = "polling"
    telegram_webhook_url: str | None = None
    telegram_webhook_path: str = "/telegram/webhook"
    telegram_webhook_secret: str | None = None
    bot_language: str = "Persian"

    # Initial owner (numeric Telegram user ID)
    owner_telegram_id: int | None = None

    # LLM provider (used starting in Phase 3)
    llm_api_key: str = Field(default="", repr=False)
    llm_model: str = "openrouter/openai/gpt-4o-mini"
    llm_provider_url: str = "https://openrouter.ai/api/v1"

    # Optional Redis (used when needed in later phases)
    redis_url: str | None = None

    @field_validator("owner_telegram_id", mode="before")
    @classmethod
    def _parse_empty_owner_id(cls, value: object) -> object:
        if value == "" or value is None:
            return None
        return int(value)

    @field_validator("telegram_webhook_url", "telegram_webhook_secret", "redis_url", mode="before")
    @classmethod
    def _empty_str_to_none(cls, value: object) -> object:
        if isinstance(value, str) and value.strip() == "":
            return None
        return value

    @field_validator("telegram_webhook_path")
    @classmethod
    def _normalize_webhook_path(cls, value: str) -> str:
        path = value.strip()
        if not path.startswith("/"):
            path = f"/{path}"
        return path

    @field_validator("log_level")
    @classmethod
    def _normalize_log_level(cls, value: str) -> str:
        return value.strip().upper()

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def has_bot_token(self) -> bool:
        return bool(self.telegram_bot_token and self.telegram_bot_token.strip())

    @property
    def resolved_bot_language(self) -> str:
        """Expand common ISO language codes to readable names for LLM prompts."""
        raw = self.bot_language.strip()
        aliases = {
            "fa": "Persian",
            "per": "Persian",
            "en": "English",
            "ar": "Arabic",
            "tr": "Turkish",
        }
        return aliases.get(raw.lower(), raw or "Persian")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()

