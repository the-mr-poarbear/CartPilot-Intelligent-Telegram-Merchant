from pathlib import Path

from pytest import MonkeyPatch

from app.core.config import Settings


def test_settings_accept_existing_llm_and_owner_env_names(
    monkeypatch: MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("LLM_API_KEY", "test-key-123")
    monkeypatch.setenv("LLM_MODEL", "openrouter/anthropic/claude-3.5-sonnet")
    monkeypatch.setenv("LLM_PROVIDER_URL", "https://openrouter.ai/api/v1")
    monkeypatch.setenv("OWNER_TELEGRAM_ID", "987654321")
    monkeypatch.setenv("TELEGRAM_WEBHOOK_PATH", "custom/hook")

    settings = Settings(_env_file=tmp_path / "nonexistent.env")

    assert settings.llm_api_key == "test-key-123"
    assert settings.llm_model == "openrouter/anthropic/claude-3.5-sonnet"
    assert settings.llm_provider_url == "https://openrouter.ai/api/v1"
    assert settings.owner_telegram_id == 987654321
    assert settings.telegram_webhook_path == "/custom/hook"


def test_settings_empty_optional_values_become_none(
    monkeypatch: MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("OWNER_TELEGRAM_ID", "")
    monkeypatch.setenv("TELEGRAM_WEBHOOK_URL", "")
    monkeypatch.setenv("TELEGRAM_WEBHOOK_SECRET", "   ")
    monkeypatch.setenv("REDIS_URL", "")

    settings = Settings(_env_file=tmp_path / "nonexistent.env")

    assert settings.owner_telegram_id is None
    assert settings.telegram_webhook_url is None
    assert settings.telegram_webhook_secret is None
    assert settings.redis_url is None
