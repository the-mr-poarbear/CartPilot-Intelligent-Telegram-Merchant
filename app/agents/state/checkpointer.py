import logging
from typing import Any

from app.core.config import Settings

logger = logging.getLogger(__name__)

_checkpointer: Any = None
_checkpointer_cm: Any = None


def _to_psycopg_url(database_url: str) -> str:
    return database_url.replace("postgresql+asyncpg://", "postgresql://").replace(
        "postgresql+psycopg://", "postgresql://"
    )


async def init_checkpointer(settings: Settings) -> Any:
    """Initialize LangGraph checkpointer (PostgreSQL when available, else in-memory)."""
    global _checkpointer, _checkpointer_cm

    from langgraph.checkpoint.memory import MemorySaver

    if settings.database_url.startswith("postgresql") and settings.app_env != "testing":
        try:
            from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

            pg_url = _to_psycopg_url(settings.database_url)
            cm = AsyncPostgresSaver.from_conn_string(pg_url)
            saver = await cm.__aenter__()
            await saver.setup()
            _checkpointer_cm = cm
            _checkpointer = saver
            logger.info("Initialized PostgreSQL LangGraph checkpointer")
            return _checkpointer
        except Exception:
            logger.warning(
                "Falling back to in-memory LangGraph checkpointer "
                "(install langgraph-checkpoint-postgres + psycopg for persistent PG checkpoints)",
                exc_info=True,
            )

    _checkpointer = MemorySaver()
    _checkpointer_cm = None
    return _checkpointer


def get_checkpointer() -> Any:
    """Return active checkpointer, lazily creating MemorySaver if not initialized."""
    global _checkpointer
    if _checkpointer is None:
        from langgraph.checkpoint.memory import MemorySaver

        _checkpointer = MemorySaver()
    return _checkpointer


async def close_checkpointer() -> None:
    """Close PostgreSQL checkpointer connection pool cleanly on shutdown."""
    global _checkpointer, _checkpointer_cm
    if _checkpointer_cm is not None:
        await _checkpointer_cm.__aexit__(None, None, None)
    _checkpointer_cm = None
    _checkpointer = None
