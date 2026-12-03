"""Builds the authenticated Principal (identity, roles and scopes) from an access token."""

from sqlalchemy.orm import Session

from contextgate.auth.principal import Principal
from contextgate.auth.tokens import decode_access_token
from contextgate.core.errors import AuthenticationError
from contextgate.db.repositories import identity, rbac
from contextgate.db.tenant_context import set_tenant_context


def build_principal(session: Session, access_token: str) -> Principal:
    """Verify the token, scope the session to its tenant and load roles and scopes.

    The tenant id comes from the signed token claims, never from request input. From here
    on, PostgreSQL Row-Level Security limits every query to that tenant.
    """
    claims = decode_access_token(access_token)
    set_tenant_context(session, claims.tenant_id)

    user = identity.get_active_user(session, user_id=claims.user_id, tenant_id=claims.tenant_id)
    if user is None:
        raise AuthenticationError("Invalid or expired token.")
    roles, scopes = rbac.get_roles_and_scopes(session, tenant_id=user.tenant_id, user_id=user.id)
    return Principal(
        user_id=user.id,
        tenant_id=user.tenant_id,
        email=user.email,
        roles=roles,
        scopes=scopes,
    )
