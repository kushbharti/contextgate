"""Database queries for roles and scopes."""

import uuid
from collections import defaultdict

from sqlalchemy import and_, select
from sqlalchemy.orm import Session

from contextgate.db.models import Role, RoleScope, UserRole


def get_roles_and_scopes(
    session: Session, *, tenant_id: uuid.UUID, user_id: uuid.UUID
) -> tuple[frozenset[str], frozenset[str]]:
    """Return the role names and the combined scopes of one user."""
    role_names = session.scalars(
        select(Role.name)
        .join(UserRole, and_(UserRole.role_id == Role.id, UserRole.tenant_id == Role.tenant_id))
        .where(UserRole.user_id == user_id, UserRole.tenant_id == tenant_id)
    ).all()
    scopes = session.scalars(
        select(RoleScope.scope)
        .join(
            UserRole,
            and_(UserRole.role_id == RoleScope.role_id, UserRole.tenant_id == RoleScope.tenant_id),
        )
        .where(UserRole.user_id == user_id, UserRole.tenant_id == tenant_id)
        .distinct()
    ).all()
    return frozenset(role_names), frozenset(scopes)


def get_role_names_by_user(session: Session, *, tenant_id: uuid.UUID) -> dict[uuid.UUID, list[str]]:
    """Map each user id in a tenant to the names of their roles."""
    rows = session.execute(
        select(UserRole.user_id, Role.name)
        .select_from(UserRole)
        .join(Role, and_(Role.id == UserRole.role_id, Role.tenant_id == UserRole.tenant_id))
        .where(UserRole.tenant_id == tenant_id)
    ).all()
    names_by_user: dict[uuid.UUID, list[str]] = defaultdict(list)
    for user_id, role_name in rows:
        names_by_user[user_id].append(role_name)
    return dict(names_by_user)
