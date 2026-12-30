from types import SimpleNamespace
from unittest.mock import AsyncMock

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.api.routes import webhook


def _make_webhook_app() -> FastAPI:
    app = FastAPI()
    app.include_router(webhook.router)
    app.state.bot = SimpleNamespace(id=1)
    app.state.dispatcher = SimpleNamespace(feed_update=AsyncMock())
    return app


async def test_webhook_rejects_missing_or_wrong_secret(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr(
        webhook,
        "get_settings",
        lambda: SimpleNamespace(telegram_webhook_secret="super-secret"),
    )
    app = _make_webhook_app()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        missing = await client.post("/telegram/webhook", json={"update_id": 1})
        wrong = await client.post(
            "/telegram/webhook",
            json={"update_id": 1},
            headers={"X-Telegram-Bot-Api-Secret-Token": "wrong"},
        )

    assert missing.status_code == 403
    assert wrong.status_code == 403
    app.state.dispatcher.feed_update.assert_not_awaited()


async def test_webhook_returns_503_when_bot_uninitialized(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr(
        webhook,
        "get_settings",
        lambda: SimpleNamespace(telegram_webhook_secret="ok-secret"),
    )
    app = FastAPI()
    app.include_router(webhook.router)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post(
            "/telegram/webhook",
            json={"update_id": 1},
            headers={"X-Telegram-Bot-Api-Secret-Token": "ok-secret"},
        )

    assert resp.status_code == 503


async def test_webhook_rejects_malformed_payload(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr(
        webhook,
        "get_settings",
        lambda: SimpleNamespace(telegram_webhook_secret="ok-secret"),
    )
    app = _make_webhook_app()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        bad_json = await client.post(
            "/telegram/webhook",
            content=b"{not-json",
            headers={
                "Content-Type": "application/json",
                "X-Telegram-Bot-Api-Secret-Token": "ok-secret",
            },
        )
        bad_update = await client.post(
            "/telegram/webhook",
            json={"not_an_update": True},
            headers={"X-Telegram-Bot-Api-Secret-Token": "ok-secret"},
        )

    assert bad_json.status_code == 400
    assert bad_update.status_code == 400
    app.state.dispatcher.feed_update.assert_not_awaited()


async def test_webhook_accepts_valid_update(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr(
        webhook,
        "get_settings",
        lambda: SimpleNamespace(telegram_webhook_secret="ok-secret"),
    )
    app = _make_webhook_app()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post(
            "/telegram/webhook",
            json={"update_id": 42},
            headers={"X-Telegram-Bot-Api-Secret-Token": "ok-secret"},
        )

    assert resp.status_code == 200
    assert resp.json() == {"ok": True}
    app.state.dispatcher.feed_update.assert_awaited_once()
