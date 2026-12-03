"""Database engines and session management.

The application connects as a restricted role, so PostgreSQL enforces Row-Level Security
on every query. The admin engine (table owner) is for the developer CLI only and
bypasses RLS.
"""

from collections.abc import Iterator
from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from contextgate.core.config import get_settings
from contextgate.db import tenant_context  # noqa: F401  (registers the tenant-context hook)


@lru_cache
def get_engine() -> Engine:
    """Create the process-wide engine for the restricted application role."""
    settings = get_settings()
    return create_engine(
        settings.app_database_url,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_pre_ping=True,
    )


@lru_cache
def get_session_factory() -> sessionmaker[Session]:
    """Return the session factory bound to the restricted application engine."""
    return sessionmaker(bind=get_engine(), expire_on_commit=False)


@lru_cache
def get_admin_engine() -> Engine:
    """Engine for the table owner. Bypasses RLS: developer CLI and maintenance only."""
    return create_engine(get_settings().database_url, pool_pre_ping=True)


@lru_cache
def get_admin_session_factory() -> sessionmaker[Session]:
    """Session factory for the admin engine."""
    return sessionmaker(bind=get_admin_engine(), expire_on_commit=False)


def get_session() -> Iterator[Session]:
    """FastAPI dependency that yields a session and always closes it.

    Callers commit explicitly; an uncommitted transaction is rolled back on close.
    """
    with get_session_factory()() as session:
        yield session
