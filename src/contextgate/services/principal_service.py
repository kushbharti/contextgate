"""Builds the authenticated Principal (identity, roles and scopes) from an access token."""

from sqlalchemy.orm import Session

from contextgate.auth.principal import Principal
from contextgate.auth.tokens import decode_access_token
from contextgate.core.errors import AuthenticationError
from contextgate.db.repositories import identity, rbac


def build_principal(session: Session, access_token: str) -> Principal:
    """Verify the token, re-check the user in the database and load roles and scopes.

    Roles and scopes are read fresh on every request, so a role change takes effect
    immediately instead of waiting for the access token to expire.
    """
    claims = decode_access_token(access_token)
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
