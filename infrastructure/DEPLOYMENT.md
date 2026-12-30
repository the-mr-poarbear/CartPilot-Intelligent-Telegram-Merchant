# CartPilot — Production Deployment Checklist

## 1. Secrets & Environment
- [ ] Set `APP_ENV=production` and `DEBUG=false`.
- [ ] Generate a strong `POSTGRES_PASSWORD` and matching `DATABASE_URL`.
- [ ] Generate a random `TELEGRAM_WEBHOOK_SECRET` (e.g. `python -c "import secrets; print(secrets.token_urlsafe(32))"`).
- [ ] Set `TELEGRAM_MODE=webhook` and `TELEGRAM_WEBHOOK_URL=https://<your-domain>/telegram/webhook`.
- [ ] Set `OWNER_TELEGRAM_ID` to the store owner's numeric Telegram user ID.
- [ ] Set `LLM_API_KEY` and a reliable non-`:free` `LLM_MODEL` (e.g. `openrouter/openai/gpt-4o-mini`).
- [ ] Confirm `.env` is **not** committed to Git and contains no placeholder values.

## 2. Dependencies & Containers
- [ ] Ensure `pyproject.toml` extras installed in Docker include `ai` and `postgres-checkpoint` so LangGraph checkpoints persist in PostgreSQL across restarts.
- [ ] Build and start services:
  ```bash
  docker compose up -d --build
  ```
- [ ] Confirm `alembic upgrade head` ran cleanly (`alembic current` matches head).

## 3. Networking & TLS
- [ ] Configure a TLS reverse proxy (Nginx / Caddy / Traefik) forwarding HTTPS traffic to `http://127.0.0.1:8000`.
- [ ] Do **not** expose PostgreSQL port `5432` publicly in production.
- [ ] Restrict Redis port `6379` if the `cache` profile is enabled.

## 4. Verification
- [ ] `GET https://<your-domain>/health` returns `200 OK`.
- [ ] `GET https://<your-domain>/ready` returns `200 OK`.
- [ ] Send `/start` and `/myrole` from the owner account and verify role is `owner`.
- [ ] Configure store card details with `/setcard` (or owner `set_card` tool).
- [ ] Confirm webhook rejects requests missing `X-Telegram-Bot-Api-Secret-Token` with `403`.

## 5. Operations & Backups
- [ ] Schedule regular `pg_dump` backups of PostgreSQL (including LangGraph checkpoint tables).
- [ ] Monitor structured logs for `LLMProviderError`, Telegram delivery warnings, and webhook `403`/`400` spikes.
- [ ] Keep `/dev` trace mode off during normal operation (`/dadev`).
