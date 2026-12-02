"""Shared FastAPI dependencies."""

from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from contextgate.auth.principal import Principal
from contextgate.core.errors import AuthenticationError
from contextgate.db.session import get_session
from contextgate.services import auth_service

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
    return auth_service.authenticate_access_token(session, credentials.credentials)


CurrentPrincipal = Annotated[Principal, Depends(get_current_principal)]
