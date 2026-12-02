"""The authenticated caller, built only from a verified access token."""

import uuid
from dataclasses import dataclass


@dataclass(frozen=True)
class Principal:
    """Who is making the request. Roles and scopes are added in Task 1.4."""

    user_id: uuid.UUID
    tenant_id: uuid.UUID
    email: str
