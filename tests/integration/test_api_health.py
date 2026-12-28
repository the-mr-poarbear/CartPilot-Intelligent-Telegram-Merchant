from collections.abc import AsyncIterator

from httpx import ASGITransport, AsyncClient
from pytest import MonkeyPatch
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies.database import get_db_session
from app.core.config import get_settings
from app.main import create_app


async def test_health_and_ready_endpoints(
    db_session: AsyncSession,
    monkeypatch: MonkeyPatch,
) -> None:
    monkeypatch.setenv("APP_ENV", "testing")
    get_settings.cache_clear()
    app = create_app()

    async def _override_session() -> AsyncIterator[AsyncSession]:
        yield db_session

    app.dependency_overrides[get_db_session] = _override_session

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        health_resp = await client.get("/health")
        ready_resp = await client.get("/ready")

    assert health_resp.status_code == 200
    assert health_resp.json()["status"] == "ok"
    assert ready_resp.status_code == 200
    assert ready_resp.json()["database"] == "connected"
    get_settings.cache_clear()


async def test_webhook_rejects_invalid_secret(monkeypatch: MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "testing")
    monkeypatch.setenv("TELEGRAM_WEBHOOK_SECRET", "super-secret")
    get_settings.cache_clear()
    app = create_app()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post(
            "/telegram/webhook",
            json={"update_id": 1},
            headers={"X-Telegram-Bot-Api-Secret-Token": "wrong-secret"},
        )

    assert resp.status_code == 403
    get_settings.cache_clear()
