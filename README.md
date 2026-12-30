**English** | [فارسی](README.fa.md)

# CartPilot — An Intelligent Merchant for Telegram

CartPilot is an AI-powered Telegram commerce assistant built as a modular monolith with **Python 3.12+**, **FastAPI**, **SQLAlchemy 2.0 (async)**, **Alembic**, **PostgreSQL 16**, **aiogram 3.x**, **LangGraph**, and **LiteLLM** (OpenRouter / OpenAI-compatible providers).

Customers discover products, browse interactive button menus, place orders, upload payment receipts (photo, PDF, or text), track order history, and escalate to human support through natural-language Telegram chat. Administrators and the store owner manage categories, dynamic attributes, products, inventory, CSV batch imports/exports, orders, payments, tickets, sales reports, and store card details from the same bot.

> **Core design principle:** LLMs orchestrate conversations and tool selection; **all** authentication, RBAC, pricing, inventory decrements, state transitions, payment verification, role changes, and SQL sales reports are enforced deterministically by backend services.

---

## Features

- **Role-Based Auth (Numeric Telegram ID only)** — `owner`, `admin`, `support`, `customer`. Auto-provisions customers on first message and idempotently bootstraps `OWNER_TELEGRAM_ID`. Usernames are never used for auth.
- **Hierarchical Dynamic Catalog** — Multi-level categories, configurable category attributes (`string`, `integer`, `decimal`, `boolean`, units, `allowed_values`, required/filterable flags), product media, soft archiving, and `FOR UPDATE` non-negative inventory.
- **Full-Tree Discovery & Persian Search** — `get_categories` returns the full nested category tree with readable `path` strings by default, and product keyword search normalizes Persian ZWNJ (`\u200c`) and Arabic `ي`/`ك` variants.
- **Interactive Telegram Storefront** — Paginated inline keyboards (10 products per page), category drill-down with *"View all in category"*, product detail cards, and *"Order this product"* AI handoff synced with LangGraph state.
- **Customer & Admin LangGraph Agents** — Separate role-scoped agents with PostgreSQL-backed persistent checkpoints (`langgraph-checkpoint-postgres` + `psycopg[binary]`, with automatic `MemorySaver` fallback in dev/tests).
- **Orders & Manual Payment Verification** — Backend-authoritative DB prices, transactional stock decrements, price/name/address snapshots, idempotency keys, photo/PDF/verbatim text receipts, untagged receipt confirmation buttons, and owner/admin inline **Approve / Reject** buttons with replay protection.
- **Batch CSV Import & Export** — UTF-8-SIG export/import for categories, attributes, and products with partial-success per-row error reports, plain non-scientific prices, armed interactive upload buttons, and header auto-detection. Includes a Persian tech-store seed dataset in `data/seed/`.
- **Human Support Tickets** — Customers escalate via AI (`ask_human`); staff receive clickable Telegram contact cards (`tg://user?id=...`) and manage status via inline **Assign / Resolve** buttons.
- **Localization-Ready Messages** — All static Telegram copy and inline button labels live in a single file: [`app/bot/messages.py`](app/bot/messages.py) (currently translated to Persian).
- **Owner Dev Trace Mode** — `/dev` and `/dadev` emit a separate live HTML trace message for every LangGraph node (`agent` / `tools`) with latency, decisions, tool args/results, and state deltas.

---

## Architecture

```text
app/
├── main.py                  # FastAPI lifespan (logging, DB, owner bootstrap, checkpointer, polling/webhook)
├── api/
│   ├── dependencies/        # Database session dependencies
│   └── routes/              # /health, /ready, /telegram/webhook
├── bot/
│   ├── factory.py           # Dispatcher wiring (AuthMiddleware as outer_middleware!)
│   ├── polling.py           # Standalone local polling runner
│   ├── chat_mode.py         # Staff chat mode (/mode) + owner dev mode (/dev, /dadev)
│   ├── formatting.py        # Markdown -> Telegram-safe HTML converter (handles Persian/RTL tables)
│   ├── messages.py          # Single centralized file for all static messages & button labels
│   ├── filters/             # Role & permission filters
│   ├── middlewares/         # AuthMiddleware (loads DB identity + injects services)
│   ├── keyboards/           # Inline keyboards (browse, pagination, payment, ticket, CSV)
│   └── handlers/            # Telegram command, callback, media, and chat routers
├── agents/
│   ├── customer/            # Customer LangGraph agent
│   ├── admin/               # Role-filtered Admin LangGraph agent
│   ├── prompts/             # Compact system prompts
│   ├── state/               # Typed states + PostgreSQL/Memory checkpointer
│   └── trace.py             # Live per-node trace event & HTML formatter
├── tools/
│   ├── customer/            # Customer tool schemas & executor
│   └── admin/               # Permission-filtered admin tool schemas & executor
├── services/                # Deterministic business logic (auth, catalog, batch CSV, order, payment, store, ticket, LLM)
├── repositories/            # Async SQLAlchemy data access
├── models/                  # SQLAlchemy 2.0 ORM models + enums & transitions
├── schemas/                 # Pydantic v2 validation schemas
├── core/                    # Settings, logging, exceptions, Permission matrix
└── database/                # Async engine, session factory, declarative Base
migrations/                  # Alembic migrations (keep revision IDs <= 32 chars for PostgreSQL)
data/seed/                   # Persian tech-store seed CSV generator & validated CSV files
infrastructure/              # Entrypoint script & DEPLOYMENT.md checklist
tests/                       # Unit & integration tests (SQLite in-memory + mocked LLM)
```

---

## Role & Permission Matrix

| Capability | Customer | Support | Admin | Owner |
| --- | :---: | :---: | :---: | :---: |
| Browse catalog, order, submit payment, ask human | ✅ | ✅ | ✅ | ✅ |
| View/manage tickets, view orders & customers | — | ✅ | ✅ | ✅ |
| Manage categories, attributes, products, inventory, CSV import/export | — | — | ✅ | ✅ |
| Manage order states, view/verify payments, SQL sales reports, list staff | — | — | ✅ | ✅ |
| Add/remove staff (`/addadmin`, `/removeadmin`), `set_card` / `/setcard`, `/dev` trace mode | — | — | — | ✅ |

> **Never exposed as LLM tools:** `approve_payment`, `reject_payment`, `add_admin`, `remove_admin`, and arbitrary SQL execution.

---

## Slash Commands

### General & Shopping
- `/start` — Register and greet CartPilot
- `/help` — Show commands permitted for your role
- `/myrole` — Show numeric Telegram ID, role, and account status
- `/categories [parent_id]` — Browse categories with interactive buttons
- `/category <id>` — View category details and dynamic attributes
- `/products [keyword]` — Search active products (10/page interactive buttons)
- `/product <id>` — View full product details
- `/orders` — List your recent orders (paginated)
- `/order <id>` — View order details
- `/paymentinfo` — View store bank card number and transfer instructions
- `/pay <order_id> <receipt>` — Submit text payment proof (or upload photo/PDF with caption `/pay <order_id>`)

### Admin & Support
- `/mode customer|admin` — Switch staff chat mode
- `/tickets [open|assigned|resolved]` — List and manage support tickets
- `/pendingpayments` — Review pending receipts with Approve/Reject buttons
- `/addcategory <name> | [desc] | [parent_id]` — Create category
- `/addattr <cat_id> | <name> | <type> | [req] | [filt] | [unit] | [v1,v2]` — Add dynamic attribute
- `/addproduct <cat_id> | <name> | <price> | <stock> | [desc] | [k=v,...]` — Create product
- `/setstock <id> <set|increase|decrease> <qty>` — Adjust inventory safely
- `/archiveproduct <id>` — Soft-archive a product
- `/csvtemplate <categories|attrs|products>` — Download CSV import template
- `/exportcategories`, `/exportattrs`, `/exportproducts` — Export tables as UTF-8-SIG CSV
- Upload CSV with caption `/importcategories`, `/importattrs`, or `/importproducts` (or upload uncaptioned `.csv` in `admin` mode to auto-detect)

### Owner Only
- `/admins` — List staff accounts (`admin`+)
- `/addadmin <telegram_id> [admin|support]` — Grant staff role
- `/removeadmin <telegram_id>` — Revoke staff role immediately
- `/setcard <card> | <holder> | [bank] | [iban] | [note]` — Update store payment info (also available via the owner-only `set_card` agent tool)
- `/dev` / `/dadev` — Enable or disable live per-node LangGraph trace messages

---

## Environment Variables

Copy `.env.example` to `.env` and fill in your values (never commit `.env`):

| Variable | Description | Default |
| --- | --- | --- |
| `APP_NAME` | Application display name | `CartPilot` |
| `APP_ENV` | `development`, `production`, or `testing` | `development` |
| `DEBUG` | Enable debug mode | `false` |
| `LOG_LEVEL` | Logging level (`INFO`, `DEBUG`, ...) | `INFO` |
| `POSTGRES_USER` / `POSTGRES_PASSWORD` / `POSTGRES_DB` | PostgreSQL container credentials | `cartpilot` |
| `DATABASE_URL` | Async SQLAlchemy URL (`postgresql+asyncpg://...`) | `localhost:5432/cartpilot` |
| `TELEGRAM_BOT_TOKEN` | Bot token from `@BotFather` | *(required)* |
| `TELEGRAM_MODE` | `polling` (local dev) or `webhook` (production) | `polling` |
| `TELEGRAM_WEBHOOK_URL` | Public HTTPS URL ending in `TELEGRAM_WEBHOOK_PATH` | *(webhook only)* |
| `TELEGRAM_WEBHOOK_PATH` | FastAPI webhook route path | `/telegram/webhook` |
| `TELEGRAM_WEBHOOK_SECRET` | Random secret validated via `X-Telegram-Bot-Api-Secret-Token` | *(recommended in prod)* |
| `OWNER_TELEGRAM_ID` | Initial owner numeric Telegram user ID | *(required)* |
| `LLM_API_KEY` | Provider API key (e.g. OpenRouter key) | *(required for AI)* |
| `LLM_MODEL` | Model identifier (e.g. `openrouter/openai/gpt-4o-mini`) | `openrouter/openai/gpt-4o-mini` |
| `LLM_PROVIDER_URL` | OpenAI-compatible API base URL | `https://openrouter.ai/api/v1` |
| `REDIS_URL` | Optional Redis URL (profile `cache`) | *(optional)* |

---

## Local Setup

1. Create a Python 3.12 virtual environment and install dependencies (including AI and persistent PostgreSQL checkpoints):
   ```powershell
   py -3.12 -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -e ".[ai,postgres-checkpoint,dev]"
   ```
2. Copy `.env.example` to `.env` and set `TELEGRAM_BOT_TOKEN`, `OWNER_TELEGRAM_ID`, `DATABASE_URL`, and `LLM_API_KEY`.
3. Start PostgreSQL and wait until it is healthy:
   ```powershell
   docker compose up -d --wait postgres
   ```
4. Apply database migrations:
   ```powershell
   alembic upgrade head
   ```
5. Run FastAPI + Telegram bot (polling mode):
   ```powershell
   uvicorn app.main:app --reload
   ```
   Or standalone polling:
   ```powershell
   python -m app.bot.polling
   ```

### Loading the Sample Persian Tech-Store Seed Data
Validated sample CSVs are in `data/seed/`:
1. `categories.csv` (14 categories, 3 levels deep)
2. `category_attributes.csv` (73 attributes)
3. `products.csv` (150 products)

Send them to the bot as owner/admin in `admin` mode in that exact order (using `/importcategories`, `/importattrs`, `/importproducts` captions or direct uncaptioned upload).

---

## Production Deployment (Docker & Webhooks)

1. See [`infrastructure/DEPLOYMENT.md`](infrastructure/DEPLOYMENT.md) for the full production checklist.
2. Set `APP_ENV=production`, `DEBUG=false`, `TELEGRAM_MODE=webhook`, `TELEGRAM_WEBHOOK_URL=https://your-domain.com/telegram/webhook`, and a strong random `TELEGRAM_WEBHOOK_SECRET`.
3. Put a TLS-terminating reverse proxy (Nginx, Caddy, or Traefik) in front of port `8000`.
4. Launch the stack:
   ```bash
   docker compose up -d --build
   ```
5. Health endpoints:
   - `GET /health` — liveness check
   - `GET /ready` — database readiness check

---

## Customizing Language / Copy

All static Telegram messages, help text, error prompts, and inline button labels live in [`app/bot/messages.py`](app/bot/messages.py) (currently in Persian). Edit that file to adjust copy or translate to another language — keep `{placeholder}` names, slash commands, and HTML tags intact.

---

## Testing & Linting

```powershell
pytest -q
ruff check .
ruff format --check .
```

Tests run against in-memory SQLite with scripted fake LLMs and mock Telegram bots, so no API keys or running Postgres instance are required.

---

## Troubleshooting

- **OpenRouter `429 RateLimitError` on `:free` models:** Upstream free-tier pools are globally shared and throttle intermittently. Switch `LLM_MODEL` to a low-cost paid model (e.g. `openrouter/openai/gpt-4o-mini` or `openrouter/google/gemini-2.5-flash`).
- **Alembic revision ID length error on PostgreSQL:** `alembic_version.version_num` defaults to `VARCHAR(32)`. Keep new migration revision IDs ≤ 32 characters.
- **Persistent checkpoints fallback warning:** Install `pip install -e ".[postgres-checkpoint]"` so `AsyncPostgresSaver` is used instead of `MemorySaver`.
