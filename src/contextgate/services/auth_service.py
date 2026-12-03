"""Authentication use cases: login, token refresh and logout."""

import hashlib
import logging
import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from contextgate.auth.passwords import (
    DUMMY_PASSWORD_HASH,
    hash_password,
    needs_rehash,
    verify_password,
)
from contextgate.auth.tokens import create_access_token
from contextgate.core.config import get_settings
from contextgate.core.errors import AuthenticationError
from contextgate.db.models import User
from contextgate.db.repositories import identity, refresh_tokens
from contextgate.db.tenant_context import set_tenant_context

logger = logging.getLogger(__name__)

_INVALID_CREDENTIALS = "Invalid credentials."
_INVALID_REFRESH_TOKEN = "Invalid or expired refresh token."


@dataclass(frozen=True)
class TokenPair:
    access_token: str
    refresh_token: str
    expires_in: int


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _hash_refresh_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _new_refresh_token_value(tenant_id: uuid.UUID) -> str:
    """Refresh tokens look like '<tenant_id>.<secret>'.

    The prefix only tells the server which tenant context to open before the lookup.
    It grants nothing: the row is found by the hash of the whole token, under RLS.
    """
    return f"{tenant_id}.{secrets.token_urlsafe(48)}"


def _tenant_id_from_refresh_token(token: str) -> uuid.UUID:
    prefix, separator, secret = token.partition(".")
    if not separator or not secret:
        raise AuthenticationError(_INVALID_REFRESH_TOKEN)
    try:
        return uuid.UUID(prefix)
    except ValueError as exc:
        raise AuthenticationError(_INVALID_REFRESH_TOKEN) from exc


def _issue_tokens(session: Session, user: User, family_id: uuid.UUID, now: datetime) -> TokenPair:
    """Create an access token and a new refresh token in the given family."""
    settings = get_settings()
    refresh_value = _new_refresh_token_value(user.tenant_id)
    refresh_tokens.add(
        session,
        tenant_id=user.tenant_id,
        user_id=user.id,
        family_id=family_id,
        token_hash=_hash_refresh_token(refresh_value),
        expires_at=now + timedelta(days=settings.refresh_token_ttl_days),
    )
    access_token, expires_in = create_access_token(user.id, user.tenant_id)
    return TokenPair(access_token=access_token, refresh_token=refresh_value, expires_in=expires_in)


def login(session: Session, *, tenant_slug: str, email: str, password: str) -> TokenPair:
    """Verify credentials and start a new refresh-token family."""
    user: User | None = None
    tenant_id = identity.resolve_active_tenant_id(session, tenant_slug)
    if tenant_id is not None:
        set_tenant_context(session, tenant_id)
        user = identity.get_login_user(session, tenant_id=tenant_id, email=email)

    # Always run one Argon2 verification so unknown users take as long as known ones.
    stored_hash = user.password_hash if user is not None else DUMMY_PASSWORD_HASH
    password_ok = verify_password(stored_hash, password)

    if user is None or not password_ok:
        logger.warning("login_failed", extra={"tenant_slug": tenant_slug})
        raise AuthenticationError(_INVALID_CREDENTIALS)

    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)

    tokens = _issue_tokens(session, user, family_id=uuid.uuid4(), now=_utc_now())
    session.commit()
    logger.info(
        "login_succeeded",
        extra={"user_id": str(user.id), "tenant_id": str(user.tenant_id)},
    )
    return tokens


def refresh(session: Session, *, refresh_token: str) -> TokenPair:
    """Exchange a valid refresh token for a new pair. The old token becomes unusable."""
    now = _utc_now()
    tenant_id = _tenant_id_from_refresh_token(refresh_token)
    set_tenant_context(session, tenant_id)
    stored = refresh_tokens.get_by_hash_for_update(session, _hash_refresh_token(refresh_token))

    if stored is None or stored.revoked_at is not None:
        raise AuthenticationError(_INVALID_REFRESH_TOKEN)

    if stored.used_at is not None:
        # An already-rotated token was presented again: treat the family as stolen.
        refresh_tokens.revoke_family(session, stored.family_id, now)
        session.commit()
        logger.warning(
            "refresh_token_reuse_detected",
            extra={"user_id": str(stored.user_id), "tenant_id": str(stored.tenant_id)},
        )
        raise AuthenticationError(_INVALID_REFRESH_TOKEN)

    if stored.expires_at <= now:
        raise AuthenticationError(_INVALID_REFRESH_TOKEN)

    user = identity.get_active_user(session, user_id=stored.user_id, tenant_id=stored.tenant_id)
    if user is None:
        refresh_tokens.revoke_family(session, stored.family_id, now)
        session.commit()
        raise AuthenticationError(_INVALID_REFRESH_TOKEN)

    stored.used_at = now
    tokens = _issue_tokens(session, user, family_id=stored.family_id, now=now)
    session.commit()
    return tokens


def logout(session: Session, *, refresh_token: str) -> None:
    """Revoke the login that issued this refresh token. Unknown tokens are ignored."""
    try:
        tenant_id = _tenant_id_from_refresh_token(refresh_token)
    except AuthenticationError:
        return
    set_tenant_context(session, tenant_id)
    stored = refresh_tokens.get_by_hash_for_update(session, _hash_refresh_token(refresh_token))
    if stored is not None:
        refresh_tokens.revoke_family(session, stored.family_id, _utc_now())
        session.commit()
