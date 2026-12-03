"""User routes."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict

from contextgate.api.dependencies import SessionDep, require_scope
from contextgate.auth.principal import Principal
from contextgate.auth.scopes import Scope
from contextgate.services import user_service

router = APIRouter(prefix="/users", tags=["users"])


class UserSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    full_name: str
    is_active: bool
    roles: list[str]


@router.get("", response_model=list[UserSummary])
def list_users(
    principal: Annotated[Principal, Depends(require_scope(Scope.USERS_READ))],
    session: SessionDep,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[UserSummary]:
    """List the users of the caller's tenant. Requires the users:read scope."""
    users = user_service.list_tenant_users(session, principal, limit=limit, offset=offset)
    return [UserSummary.model_validate(user) for user in users]
