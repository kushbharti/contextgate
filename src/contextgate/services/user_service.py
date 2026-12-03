"""User listing use case."""

import uuid
from dataclasses import dataclass

from sqlalchemy.orm import Session

from contextgate.auth.principal import Principal
from contextgate.db.repositories import identity, rbac


@dataclass(frozen=True)
class UserWithRoles:
    id: uuid.UUID
    email: str
    full_name: str
    is_active: bool
    roles: list[str]


def list_tenant_users(
    session: Session, principal: Principal, *, limit: int, offset: int
) -> list[UserWithRoles]:
    """List users of the caller's own tenant. The tenant comes from the verified principal."""
    users = identity.list_users(
        session, tenant_id=principal.tenant_id, limit=limit, offset=offset
    )
    roles_by_user = rbac.get_role_names_by_user(session, tenant_id=principal.tenant_id)
    return [
        UserWithRoles(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            is_active=user.is_active,
            roles=sorted(roles_by_user.get(user.id, [])),
        )
        for user in users
    ]
