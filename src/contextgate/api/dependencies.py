"""Shared FastAPI dependencies."""

import logging
from collections.abc import Callable
from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from contextgate.auth.principal import Principal
from contextgate.auth.scopes import Scope
from contextgate.core.errors import AuthenticationError, PermissionDeniedError
from contextgate.db.session import get_session
from contextgate.services import principal_service

logger = logging.getLogger(__name__)

# auto_error is off so a missing header produces our standard 401 error body.
_bearer_scheme = HTTPBearer(auto_error=False)

SessionDep = Annotated[Session, Depends(get_session)]


def get_current_principal(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)],
    session: SessionDep,
) -> Principal:
    """Identify the caller from the Bearer access token."""
    if credentials is None:
        raise AuthenticationError("Authentication required.")
    return principal_service.build_principal(session, credentials.credentials)


CurrentPrincipal = Annotated[Principal, Depends(get_current_principal)]


def require_scope(scope: Scope) -> Callable[[Principal], Principal]:
    """Default-deny check: the caller must hold this scope, otherwise 403."""

    def check_scope(principal: CurrentPrincipal) -> Principal:
        if not principal.has_scope(scope):
            logger.warning(
                "permission_denied",
                extra={
                    "user_id": str(principal.user_id),
                    "tenant_id": str(principal.tenant_id),
                    "required_scope": scope.value,
                },
            )
            raise PermissionDeniedError()
        return principal

    return check_scope
