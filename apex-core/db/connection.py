"""
Apex Core — Database Connection Layer
Async connection pool via asyncpg + sync fallback via psycopg2.
"""

import asyncpg
import psycopg2
from contextlib import asynccontextmanager, contextmanager
from loguru import logger
from config import get_settings

settings = get_settings()

# ── Async Pool (FastAPI lifecycle) ────────────────────────────────
_async_pool: asyncpg.Pool | None = None


async def init_async_pool() -> asyncpg.Pool:
    """Create the async connection pool. Called at FastAPI startup."""
    global _async_pool
    _async_pool = await asyncpg.create_pool(
        dsn=settings.asyncpg_dsn,
        min_size=2,
        max_size=10,
        command_timeout=30,
        statement_cache_size=0,  # required for PostGIS geometry types
    )
    logger.info("✅ Async DB pool initialized")
    return _async_pool


async def close_async_pool():
    global _async_pool
    if _async_pool:
        await _async_pool.close()
        logger.info("🔒 Async DB pool closed")


@asynccontextmanager
async def get_conn():
    """Acquire a connection from the async pool."""
    async with _async_pool.acquire() as conn:
        # Register PostGIS codecs
        await conn.set_type_codec(
            "geometry",
            encoder=str,
            decoder=str,
            schema="public",
            format="text",
        )
        yield conn


# ── Sync Connection (scripts / migrations) ───────────────────────
@contextmanager
def get_sync_conn():
    """Synchronous connection for CLI scripts."""
    conn = psycopg2.connect(settings.db_dsn)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


async def run_schema():
    """Apply the SQL schema file to the database."""
    import os
    schema_path = os.path.join(os.path.dirname(__file__), "schema.sql")
    with open(schema_path, "r") as f:
        sql = f.read()

    async with get_conn() as conn:
        await conn.execute(sql)
    logger.success("✅ Schema applied successfully")
