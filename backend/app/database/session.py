"""SQLAlchemy engine and session management for Neon PostgreSQL."""

import re

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings

_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None


def _normalize_database_url(url: str) -> str:
    """Normalize postgresql:// URLs to postgresql+psycopg:// for psycopg3."""
    return re.sub(r"^postgresql:", "postgresql+psycopg:", url)


def get_engine() -> Engine:
    """Return or initialize the SQLAlchemy engine with connection pooling."""
    global _engine
    if _engine is None:
        settings = get_settings()
        if not settings.database_url:
            raise RuntimeError(
                "DATABASE_URL is not configured. Set DATABASE_URL in your environment or .env file."
            )
        db_url = _normalize_database_url(settings.database_url)
        connect_args = (
            {"connect_timeout": 10}
            if db_url.startswith("postgresql")
            else {}
        )
        _engine = create_engine(
            db_url,
            connect_args=connect_args,
            pool_pre_ping=True,
            pool_size=5,
            max_overflow=10,
            pool_recycle=300,
        )
    return _engine


def get_async_engine():
    """Create a short-lived SQLAlchemy AsyncEngine for async Neon queries (requires greenlet)."""
    from sqlalchemy.ext.asyncio import create_async_engine

    settings = get_settings()
    if not settings.database_url:
        raise RuntimeError(
            "DATABASE_URL is not configured. Set DATABASE_URL in your environment or .env file."
        )
    db_url = _normalize_database_url(settings.database_url)
    return create_async_engine(db_url, pool_pre_ping=True)


def get_session_factory() -> sessionmaker[Session]:
    """Return or initialize the SQLAlchemy sessionmaker."""
    global _session_factory
    if _session_factory is None:
        _session_factory = sessionmaker(
            bind=get_engine(),
            autocommit=False,
            autoflush=False,
            expire_on_commit=False,
        )
    return _session_factory


def check_database_connection() -> bool:
    """Verify database connectivity by executing a lightweight query."""
    try:
        engine = get_engine()
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


def dispose_engine() -> None:
    """Dispose of the database engine and reset session factory on shutdown."""
    global _engine, _session_factory
    if _engine is not None:
        _engine.dispose()
        _engine = None
    _session_factory = None
