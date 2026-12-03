"""Authentication routes."""

from fastapi import APIRouter, Response, status

from contextgate.api.dependencies import CurrentPrincipal, SessionDep
from contextgate.auth.schemas import (
    CurrentUserResponse,
    LoginRequest,
    RefreshRequest,
    TokenResponse,
)
from contextgate.services import auth_service

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=TokenResponse)
def login(body: LoginRequest, session: SessionDep) -> TokenResponse:
    """Exchange tenant slug, email and password for an access and a refresh token."""
    tokens = auth_service.login(
        session, tenant_slug=body.tenant_slug, email=body.email, password=body.password
    )
    return TokenResponse.model_validate(tokens)


@router.post("/refresh", response_model=TokenResponse)
def refresh(body: RefreshRequest, session: SessionDep) -> TokenResponse:
    """Rotate a refresh token. The submitted token can never be used again."""
    tokens = auth_service.refresh(session, refresh_token=body.refresh_token)
    return TokenResponse.model_validate(tokens)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(body: RefreshRequest, session: SessionDep) -> Response:
    """Revoke the login that issued this refresh token."""
    auth_service.logout(session, refresh_token=body.refresh_token)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me", response_model=CurrentUserResponse)
def read_current_user(principal: CurrentPrincipal) -> CurrentUserResponse:
    """Return the caller's identity, roles and scopes, taken from the verified token."""
    return CurrentUserResponse(
        user_id=principal.user_id,
        tenant_id=principal.tenant_id,
        email=principal.email,
        roles=sorted(principal.roles),
        scopes=sorted(principal.scopes),
    )
