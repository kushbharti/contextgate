"""Database queries for refresh tokens."""

import uuid
from datetime import datetime

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from contextgate.db.models import RefreshToken


def add(
    session: Session,
    *,
    tenant_id: uuid.UUID,
    user_id: uuid.UUID,
    family_id: uuid.UUID,
    token_hash: str,
    expires_at: datetime,
) -> RefreshToken:
    """Store a new refresh token."""
    token = RefreshToken(
        tenant_id=tenant_id,
        user_id=user_id,
        family_id=family_id,
        token_hash=token_hash,
        expires_at=expires_at,
    )
    session.add(token)
    return token


def get_by_hash_for_update(session: Session, token_hash: str) -> RefreshToken | None:
    """Fetch a token and lock its row, so two concurrent refreshes cannot both succeed."""
    statement = select(RefreshToken).where(RefreshToken.token_hash == token_hash).with_for_update()
    return session.scalars(statement).one_or_none()


def revoke_family(session: Session, family_id: uuid.UUID, revoked_at: datetime) -> None:
    """Revoke every still-active token that descends from one login."""
    statement = (
        update(RefreshToken)
        .where(RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=revoked_at)
    )
    session.execute(statement)
