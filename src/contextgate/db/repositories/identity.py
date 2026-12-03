"""Database queries for tenants and users."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from contextgate.db.models import Tenant, User


def get_login_user(session: Session, *, tenant_slug: str, email: str) -> User | None:
    """Find an active user in an active tenant by tenant slug and email."""
    statement = (
        select(User)
        .join(Tenant, Tenant.id == User.tenant_id)
        .where(
            Tenant.slug == tenant_slug,
            User.email == email,
            User.is_active.is_(True),
            Tenant.is_active.is_(True),
        )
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
