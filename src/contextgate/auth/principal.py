"""The authenticated caller, built only from a verified access token."""

import uuid
from dataclasses import dataclass


@dataclass(frozen=True)
class Principal:
    """Who is making the request and what they may do.

    A principal with no roles has no scopes, so every protected route denies it.
    """

    user_id: uuid.UUID
    tenant_id: uuid.UUID
    email: str
    roles: frozenset[str] = frozenset()
    scopes: frozenset[str] = frozenset()

    def has_scope(self, scope: str) -> bool:
        return scope in self.scopes
