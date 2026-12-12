"""Invite employees, accept invitations and switch users on or off."""

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError

from contextgate.auth.passwords import hash_password
from contextgate.core.errors import AppError, ConflictError, NotFoundError, PermissionDeniedError
from contextgate.db.models import Role, RoleScope, Tenant, User, UserRole
from contextgate.db.tenant_context import set_tenant_context

INVITATION_HOURS = 48
MIN_PASSWORD_LENGTH = 12  # same as the create-user command


class InvalidInvitationError(AppError):
    """The invitation is wrong, expired, used or cancelled. One message for all cases."""

    status_code = 400
    code = "invalid_invitation"
    default_message = "This invitation is invalid or has expired."


class BadRequestError(AppError):
    status_code = 400
    code = "bad_request"
    default_message = "The request is not valid."


def hash_token(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_invitation(session, principal, *, email, role_name, full_name):
    """Make an invitation. Returns the details and the token (shown only this once)."""
    set_tenant_context(session, principal.tenant_id)

    email = email.strip().lower()
    if "@" not in email or len(email) > 320:
        raise BadRequestError("Enter a valid email address.")

    role = session.scalars(
        select(Role).where(Role.tenant_id == principal.tenant_id, Role.name == role_name)
    ).one_or_none()
    if role is None:
        raise NotFoundError("Role not found.")

    # an admin cannot give a role that has more rights than the admin has
    role_scopes = set(
        session.scalars(
            select(RoleScope.scope).where(
                RoleScope.role_id == role.id, RoleScope.tenant_id == principal.tenant_id
            )
        )
    )
    if not role_scopes <= set(principal.scopes):
        raise PermissionDeniedError("You cannot give a role that has more rights than yours.")

    existing_user = session.scalars(
        select(User).where(User.tenant_id == principal.tenant_id, User.email == email)
    ).one_or_none()
    if existing_user is not None:
        raise ConflictError("A user with this email already exists.")

    # a new invitation cancels older open ones for the same email
    session.execute(
        text("""
            UPDATE user_invitations SET revoked_at = now()
            WHERE tenant_id = :tenant_id AND email = :email
              AND accepted_at IS NULL AND revoked_at IS NULL
        """),
        {"tenant_id": principal.tenant_id, "email": email},
    )

    secret = secrets.token_urlsafe(32)
    token = str(principal.tenant_id) + "." + secret
    expires_at = datetime.now(UTC) + timedelta(hours=INVITATION_HOURS)

    row = session.execute(
        text("""
            INSERT INTO user_invitations
                (tenant_id, email, full_name, role_id, token_hash, invited_by, expires_at)
            VALUES
                (:tenant_id, :email, :full_name, :role_id, :token_hash, :invited_by, :expires_at)
            RETURNING id
        """),
        {
            "tenant_id": principal.tenant_id,
            "email": email,
            "full_name": full_name.strip(),
            "role_id": role.id,
            "token_hash": hash_token(token),  # only the hash is saved
            "invited_by": principal.user_id,
            "expires_at": expires_at,
        },
    ).one()
    session.commit()

    return {
        "id": row[0],
        "email": email,
        "role": role.name,
        "expires_at": expires_at,
        "invitation_token": token,
    }


def list_pending_invitations(session, principal):
    set_tenant_context(session, principal.tenant_id)
    rows = session.execute(
        text("""
            SELECT i.id, i.email, i.full_name, r.name AS role, i.expires_at
            FROM user_invitations i
            JOIN roles r ON r.id = i.role_id AND r.tenant_id = i.tenant_id
            WHERE i.tenant_id = :tenant_id
              AND i.accepted_at IS NULL AND i.revoked_at IS NULL AND i.expires_at > now()
            ORDER BY i.created_at DESC
        """),
        {"tenant_id": principal.tenant_id},
    ).mappings().all()
    return [dict(row) for row in rows]


def revoke_invitation(session, principal, invitation_id):
    set_tenant_context(session, principal.tenant_id)
    result = session.execute(
        text("""
            UPDATE user_invitations SET revoked_at = now()
            WHERE id = :id AND tenant_id = :tenant_id
              AND accepted_at IS NULL AND revoked_at IS NULL
        """),
        {"id": invitation_id, "tenant_id": principal.tenant_id},
    )
    if result.rowcount == 0:
        raise NotFoundError("Invitation not found.")
    session.commit()


def accept_invitation(session, *, token, password):
    """The new employee sets a password. No login is needed, the token is the proof."""
    if len(password) < MIN_PASSWORD_LENGTH:
        raise BadRequestError("The password must have at least " + str(MIN_PASSWORD_LENGTH) + " characters.")

    # the token starts with the tenant id, so we know which tenant to look in
    tenant_part, _, secret_part = token.strip().partition(".")
    try:
        tenant_id = uuid.UUID(tenant_part)
    except ValueError:
        raise InvalidInvitationError() from None
    if secret_part == "":
        raise InvalidInvitationError()

    set_tenant_context(session, tenant_id)
    invitation = session.execute(
        text("""
            SELECT id, email, full_name, role_id FROM user_invitations
            WHERE token_hash = :token_hash AND tenant_id = :tenant_id
              AND accepted_at IS NULL AND revoked_at IS NULL AND expires_at > now()
            FOR UPDATE
        """),
        {"token_hash": hash_token(token.strip()), "tenant_id": tenant_id},
    ).first()
    if invitation is None:
        raise InvalidInvitationError()

    user = User(
        tenant_id=tenant_id,
        email=invitation.email,
        password_hash=hash_password(password),
        full_name=invitation.full_name,
    )
    session.add(user)
    try:
        session.flush()
    except IntegrityError:
        session.rollback()
        raise ConflictError("A user with this email already exists.") from None

    session.add(UserRole(user_id=user.id, role_id=invitation.role_id, tenant_id=tenant_id))
    session.execute(
        text("UPDATE user_invitations SET accepted_at = now() WHERE id = :id"),
        {"id": invitation.id},
    )
    session.commit()

    tenant = session.get(Tenant, tenant_id)
    return {"email": invitation.email, "tenant_slug": tenant.slug if tenant else None}


def set_user_active(session, principal, user_id, active):
    """Switch a user of the admin's own tenant on or off."""
    set_tenant_context(session, principal.tenant_id)
    user = session.scalars(
        select(User).where(User.id == user_id, User.tenant_id == principal.tenant_id)
    ).one_or_none()
    if user is None:
        raise NotFoundError("User not found.")
    if user.id == principal.user_id and not active:
        raise ConflictError("You cannot deactivate your own account.")

    user.is_active = active
    if not active:
        # end all their logins, so a refresh token cannot be used any more
        session.execute(
            text("""
                UPDATE refresh_tokens SET revoked_at = now()
                WHERE user_id = :user_id AND tenant_id = :tenant_id AND revoked_at IS NULL
            """),
            {"user_id": user.id, "tenant_id": principal.tenant_id},
        )
    session.commit()