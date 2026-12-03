"""The catalog of scopes. Code checks these names; the database maps roles to them."""

from enum import StrEnum


class Scope(StrEnum):
    DOCUMENTS_READ = "documents:read"
    DOCUMENTS_WRITE = "documents:write"
    DOCUMENTS_DELETE = "documents:delete"
    SEARCH_QUERY = "search:query"
    ANSWER_ASK = "answer:ask"
    USERS_READ = "users:read"
    USERS_MANAGE = "users:manage"
    ROLES_MANAGE = "roles:manage"
    AUDIT_READ = "audit:read"


def parse_scopes(raw: str) -> list[Scope]:
    """Turn 'a:b,c:d' into validated scopes. Raises ValueError for unknown names."""
    names = {item.strip() for item in raw.split(",") if item.strip()}
    if not names:
        raise ValueError("At least one scope is required.")
    try:
        return sorted(Scope(name) for name in names)
    except ValueError as exc:
        valid = ", ".join(scope.value for scope in Scope)
        raise ValueError(f"Unknown scope. Valid scopes: {valid}") from exc
