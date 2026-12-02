"""Creation and verification of signed JWT access tokens (Ed25519 / EdDSA)."""

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path

import jwt

from contextgate.core.config import get_settings
from contextgate.core.errors import AuthenticationError

ALGORITHM = "EdDSA"
_REQUIRED_CLAIMS = ["exp", "iat", "sub", "tid", "jti"]


@dataclass(frozen=True)
class AccessTokenClaims:
    """The verified identity claims from an access token."""

    user_id: uuid.UUID
    tenant_id: uuid.UUID


@lru_cache
def _read_key(path: Path) -> bytes:
    try:
        return path.read_bytes()
    except FileNotFoundError as exc:
        raise RuntimeError(
            f"JWT key file not found: {path}. "
            "Run 'uv run python -m contextgate.cli generate-keys'."
        ) from exc


def create_access_token(user_id: uuid.UUID, tenant_id: uuid.UUID) -> tuple[str, int]:
    """Sign an access token. Returns the token and its lifetime in seconds."""
    settings = get_settings()
    now = datetime.now(timezone.utc)
    lifetime = timedelta(minutes=settings.access_token_ttl_minutes)
    payload = {
        "sub": str(user_id),
        "tid": str(tenant_id),
        "iss": settings.jwt_issuer,
        "aud": settings.jwt_audience,
        "iat": now,
        "exp": now + lifetime,
        "jti": uuid.uuid4().hex,
    }
    token = jwt.encode(payload, _read_key(settings.jwt_private_key_path), algorithm=ALGORITHM)
    return token, int(lifetime.total_seconds())


def decode_access_token(token: str) -> AccessTokenClaims:
    """Verify signature, expiry, issuer and audience. Raises AuthenticationError if invalid."""
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            _read_key(settings.jwt_public_key_path),
            algorithms=[ALGORITHM],
            issuer=settings.jwt_issuer,
            audience=settings.jwt_audience,
            options={"require": _REQUIRED_CLAIMS},
        )
        return AccessTokenClaims(
            user_id=uuid.UUID(payload["sub"]),
            tenant_id=uuid.UUID(payload["tid"]),
        )
    except (jwt.InvalidTokenError, ValueError) as exc:
        raise AuthenticationError("Invalid or expired token.") from exc
