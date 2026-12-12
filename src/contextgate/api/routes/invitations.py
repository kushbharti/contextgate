"""Routes to invite users, accept invitations and switch users on or off."""

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status
from pydantic import BaseModel, Field

from contextgate.api.dependencies import SessionDep, require_scope
from contextgate.auth.principal import Principal
from contextgate.auth.scopes import Scope
from contextgate.security.rate_limit import check_rate_limit
from contextgate.services import invitation_service

router = APIRouter(tags=["invitations"])

ManagerDep = Annotated[Principal, Depends(require_scope(Scope.USERS_MANAGE))]


class InvitationRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    role: str = Field(min_length=1, max_length=100)
    full_name: str = Field(min_length=1, max_length=200)


class InvitationResponse(BaseModel):
    id: uuid.UUID
    email: str
    role: str
    expires_at: datetime
    invitation_token: str  # shown only once, give it to the employee


class PendingInvitation(BaseModel):
    id: uuid.UUID
    email: str
    full_name: str
    role: str
    expires_at: datetime


class AcceptRequest(BaseModel):
    token: str = Field(min_length=1, max_length=300)
    password: str = Field(min_length=12, max_length=128)


class AcceptResponse(BaseModel):
    email: str
    tenant_slug: str | None
    message: str


@router.post("/users/invitations", response_model=InvitationResponse, status_code=201)
def invite_user(body: InvitationRequest, principal: ManagerDep, session: SessionDep):
    """Invite a person to the admin's organization. Needs the users:manage scope."""
    return invitation_service.create_invitation(
        session, principal, email=body.email, role_name=body.role, full_name=body.full_name
    )


@router.get("/users/invitations", response_model=list[PendingInvitation])
def list_invitations(principal: ManagerDep, session: SessionDep):
    """Invitations that are still open."""
    return invitation_service.list_pending_invitations(session, principal)


@router.delete("/users/invitations/{invitation_id}", status_code=status.HTTP_204_NO_CONTENT)
def cancel_invitation(invitation_id: uuid.UUID, principal: ManagerDep, session: SessionDep):
    invitation_service.revoke_invitation(session, principal, invitation_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/auth/accept-invite", response_model=AcceptResponse)
def accept_invite(body: AcceptRequest, request: Request, session: SessionDep):
    """The employee sets a password. No login is needed, the token is the proof."""
    caller = request.client.host if request.client else "unknown"
    check_rate_limit("accept-invite", caller, limit=20)

    result = invitation_service.accept_invitation(session, token=body.token, password=body.password)
    return AcceptResponse(
        email=result["email"],
        tenant_slug=result["tenant_slug"],
        message="Account created. You can now log in.",
    )


@router.post("/users/{user_id}/deactivate", status_code=status.HTTP_204_NO_CONTENT)
def deactivate_user(user_id: uuid.UUID, principal: ManagerDep, session: SessionDep):
    invitation_service.set_user_active(session, principal, user_id, False)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/users/{user_id}/activate", status_code=status.HTTP_204_NO_CONTENT)
def activate_user(user_id: uuid.UUID, principal: ManagerDep, session: SessionDep):
    invitation_service.set_user_active(session, principal, user_id, True)
    return Response(status_code=status.HTTP_204_NO_CONTENT)