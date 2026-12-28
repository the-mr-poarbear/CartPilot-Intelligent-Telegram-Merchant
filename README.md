# CartPilot — An Intelligent Merchant for Telegram

AI-powered Telegram commerce assistant built as a modular monolith with **Python 3.12+**, **FastAPI**, **SQLAlchemy 2.0 (async)**, **Alembic**, **PostgreSQL**, and **aiogram 3.x**.

> **Status:** Phase 1 (Foundation) implemented.

## Phase 1 Includes

- Modular monolith project layout
- Async PostgreSQL setup with SQLAlchemy 2.0 & Alembic migrations (all 11 core entities)
- Docker & Docker Compose configuration (PostgreSQL 16 + FastAPI/Bot app; optional Redis profile)
- FastAPI service with `/health`, `/ready`, and Telegram webhook endpoint
- aiogram 3.x bot setup supporting both polling (local dev) and webhook (production)
- Numeric Telegram-ID authentication & owner bootstrap (`OWNER_TELEGRAM_ID`)
- Role-based access control (`owner`, `admin`, `support`, `customer`)
- Core commands: `/start`, `/help`, `/myrole`, `/addadmin`, `/removeadmin`, `/admins`
- Unit & integration test suite + Ruff configuration

## Local Setup

1. Create a Python 3.12 virtual environment and install dependencies:
   ```powershell
   py -3.12 -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -e ".[dev]"
   ```
2. Copy `.env.example` to `.env` (or keep your existing `.env`) and fill in `TELEGRAM_BOT_TOKEN`, `DATABASE_URL`, and `OWNER_TELEGRAM_ID`.
3. Start PostgreSQL with Docker Compose:
   ```powershell
   docker compose up -d postgres
   ```
4. Apply database migrations:
   ```powershell
   alembic upgrade head
   ```
5. Run the application (API + Telegram bot):
   ```powershell
   uvicorn app.main:app --reload
   ```
   Or run standalone polling for local bot development:
   ```powershell
   python -m app.bot.polling
   ```

## Full Stack with Docker Compose

```powershell
docker compose up --build
```

To also start the optional Redis service (for future phases):

```powershell
docker compose --profile cache up --build
```

## Testing & Linting

```powershell
pytest
ruff check .
ruff format --check .
```

