"""Async SQLAlchemy engine with PostgreSQL primary and automatic SQLite fallback."""

from __future__ import annotations

import asyncio
import logging
from typing import AsyncGenerator

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from backend.core.config import settings
from backend.db.models import BanditPosterior, Base, SystemState

logger = logging.getLogger(__name__)

_engine: AsyncEngine | None = None
_session_factory: async_sessionmaker[AsyncSession] | None = None
_active_db_backend: str = "uninitialized"


def get_active_db_backend() -> str:
    """Return active database backend identifier ('postgresql' or 'sqlite')."""
    return _active_db_backend


async def _probe_engine(engine: AsyncEngine) -> None:
    async with engine.connect() as conn:
        await conn.execute(text("SELECT 1"))


async def _ensure_execution_log_columns(conn) -> None:
    """Add Stage-2 columns safely if an older SQLite/Postgres table exists on disk."""
    alter_statements = [
        "ALTER TABLE execution_logs ADD COLUMN session_id VARCHAR(64) NOT NULL DEFAULT 'default'",
        "ALTER TABLE execution_logs ADD COLUMN feature_vector JSON NOT NULL DEFAULT '{}'",
        "ALTER TABLE execution_logs ADD COLUMN validation_passed BOOLEAN NOT NULL DEFAULT 1",
        "ALTER TABLE execution_logs ADD COLUMN low_confidence BOOLEAN NOT NULL DEFAULT 0",
        "ALTER TABLE execution_logs ADD COLUMN consent_given BOOLEAN NOT NULL DEFAULT 0",
        "ALTER TABLE execution_logs ADD COLUMN task_subject VARCHAR(64)",
        "ALTER TABLE execution_logs ADD COLUMN task_domain VARCHAR(64)",
        "ALTER TABLE execution_logs ADD COLUMN handled BOOLEAN NOT NULL DEFAULT 1",
        "ALTER TABLE execution_logs ADD COLUMN handoff_reason VARCHAR(64)",
        "ALTER TABLE execution_logs ADD COLUMN recommended_tool_id VARCHAR(64)",
        "ALTER TABLE execution_logs ADD COLUMN suggestion_rating INTEGER",
    ]
    for stmt in alter_statements:
        try:
            await conn.execute(text(stmt))
        except Exception:
            pass


async def init_db(force_sqlite_url: str | None = None) -> str:
    """Initialize async engine (PostgreSQL primary, SQLite automatic fallback) and create tables."""
    global _engine, _session_factory, _active_db_backend

    if force_sqlite_url:
        _engine = create_async_engine(force_sqlite_url, echo=False, future=True)
        _active_db_backend = "sqlite"
    else:
        pg_engine = create_async_engine(
            settings.DATABASE_URL,
            echo=False,
            future=True,
            pool_pre_ping=True,
        )
        try:
            await asyncio.wait_for(_probe_engine(pg_engine), timeout=2.0)
            _engine = pg_engine
            _active_db_backend = "postgresql"
            logger.info("Connected to primary PostgreSQL database.")
        except Exception as exc:
            await pg_engine.dispose()
            logger.warning(
                "PostgreSQL unavailable (%s). Falling back to SQLite (%s).",
                exc,
                settings.SQLITE_FALLBACK_URL,
            )
            _engine = create_async_engine(
                settings.SQLITE_FALLBACK_URL,
                echo=False,
                future=True,
            )
            _active_db_backend = "sqlite"

    _session_factory = async_sessionmaker(
        bind=_engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )

    async with _engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        await _ensure_execution_log_columns(conn)

    # Seed SystemState & Thompson Sampling BanditPosterior rows
    async with _session_factory() as session:
        existing = await session.get(SystemState, 1)
        if existing is None:
            session.add(SystemState(id=1, theta_route=settings.DEFAULT_THETA_ROUTE))

        existing_arms = (await session.execute(select(BanditPosterior))).scalars().all()
        if not existing_arms:
            for bucket in ("low", "borderline", "high"):
                for tier in ("local_slm", "cloud_llm"):
                    session.add(
                        BanditPosterior(bucket=bucket, route_tier=tier, alpha=1.0, beta=1.0)
                    )
        await session.commit()

    return _active_db_backend


async def close_db() -> None:
    """Dispose active SQLAlchemy engine cleanly."""
    global _engine, _session_factory
    if _engine is not None:
        await _engine.dispose()
        _engine = None
        _session_factory = None


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency providing an async database session."""
    if _session_factory is None:
        await init_db()
    assert _session_factory is not None
    async with _session_factory() as session:
        yield session
