"""Database queries for tenants and users."""

import uuid

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from contextgate.db.models import Tenant, User


def resolve_active_tenant_id(session: Session, slug: str) -> uuid.UUID | None:
    """Look up an active tenant id by slug through a narrow SECURITY DEFINER function.

    This is the only query that runs before a tenant context exists. Everything else
    is filtered by Row-Level Security.
    """
    return session.execute(
        text("SELECT resolve_active_tenant_id(:slug)"), {"slug": slug}
    ).scalar()


def get_login_user(session: Session, *, tenant_id: uuid.UUID, email: str) -> User | None:
    """Find an active user by email inside one tenant."""
    statement = select(User).where(
        User.tenant_id == tenant_id,
        User.email == email,
        User.is_active.is_(True),
    )
    return session.scalars(statement).one_or_none()


def get_active_user(session: Session, *, user_id: uuid.UUID, tenant_id: uuid.UUID) -> User | None:
    """Find an active user inside an active tenant by id."""
    statement = (
        select(User)
        .join(Tenant, Tenant.id == User.tenant_id)
        .where(
            User.id == user_id,
            User.tenant_id == tenant_id,
            User.is_active.is_(True),
            Tenant.is_active.is_(True),
        )
    )
    return session.scalars(statement).one_or_none()


def list_users(session: Session, *, tenant_id: uuid.UUID, limit: int, offset: int) -> list[User]:
    """List the users of one tenant, ordered by email."""
    statement = (
        select(User)
        .where(User.tenant_id == tenant_id)
        .order_by(User.email)
        .limit(limit)
        .offset(offset)
    )
    return list(session.scalars(statement))
