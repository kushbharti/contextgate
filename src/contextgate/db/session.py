"""Database engine and session management."""

from collections.abc import Iterator
from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from contextgate.core.config import get_settings


@lru_cache
def get_engine() -> Engine:
    """Create the process-wide engine with a small connection pool."""
    settings = get_settings()
    return create_engine(
        settings.database_url,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_pre_ping=True,
    )


@lru_cache
def get_session_factory() -> sessionmaker[Session]:
    """Return the session factory bound to the shared engine."""
    return sessionmaker(bind=get_engine(), expire_on_commit=False)


def get_session() -> Iterator[Session]:
    """FastAPI dependency that yields a session and always closes it.

    Callers commit explicitly; an uncommitted transaction is rolled back on close.
    """
    with get_session_factory()() as session:
        yield session
