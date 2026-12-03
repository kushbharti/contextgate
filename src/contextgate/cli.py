"""Developer commands: JWT keys, tenants, users, roles and role assignment.

Run with ``uv run python -m contextgate.cli <command>``. These commands exist because
no management endpoints are available yet.
"""

import argparse
import sys

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from contextgate.auth.passwords import hash_password
from contextgate.auth.scopes import Scope, parse_scopes
from contextgate.core.config import get_settings
from contextgate.db.models import Role, RoleScope, Tenant, User, UserRole
from contextgate.db.session import get_admin_session_factory

MIN_PASSWORD_LENGTH = 12


def _find_tenant(session: Session, slug: str) -> Tenant | None:
    return session.scalars(select(Tenant).where(Tenant.slug == slug)).one_or_none()


def generate_keys(force: bool) -> int:
    settings = get_settings()
    private_path = settings.jwt_private_key_path
    public_path = settings.jwt_public_key_path
    if (private_path.exists() or public_path.exists()) and not force:
        print(f"Key files already exist ({private_path}). Use --force to replace them.")
        return 1

    private_key = Ed25519PrivateKey.generate()
    private_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    public_pem = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    private_path.parent.mkdir(parents=True, exist_ok=True)
    public_path.parent.mkdir(parents=True, exist_ok=True)
    private_path.write_bytes(private_pem)
    public_path.write_bytes(public_pem)
    print(f"Wrote {private_path} and {public_path}. Never commit them.")
    return 0


def create_tenant(name: str, slug: str) -> int:
    with get_admin_session_factory()() as session:
        session.add(Tenant(name=name, slug=slug))
        try:
            session.commit()
        except IntegrityError as exc:
            session.rollback()
            print(f"Could not create tenant: {exc.orig}")
            return 1
    print(f"Created tenant '{slug}'.")
    return 0


def create_user(tenant_slug: str, email: str, full_name: str, password: str) -> int:
    if len(password) < MIN_PASSWORD_LENGTH:
        print(f"Password must be at least {MIN_PASSWORD_LENGTH} characters.")
        return 1
    with get_admin_session_factory()() as session:
        tenant = _find_tenant(session, tenant_slug)
        if tenant is None:
            print(f"Tenant '{tenant_slug}' does not exist.")
            return 1
        session.add(
            User(
                tenant_id=tenant.id,
                email=email.strip().lower(),
                password_hash=hash_password(password),
                full_name=full_name,
            )
        )
        try:
            session.commit()
        except IntegrityError as exc:
            session.rollback()
            print(f"Could not create user: {exc.orig}")
            return 1
    print(f"Created user '{email.strip().lower()}' in tenant '{tenant_slug}'.")
    return 0


def create_role(tenant_slug: str, name: str, scopes_raw: str, description: str | None) -> int:
    try:
        scopes = parse_scopes(scopes_raw)
    except ValueError as exc:
        print(exc)
        return 1
    with get_admin_session_factory()() as session:
        tenant = _find_tenant(session, tenant_slug)
        if tenant is None:
            print(f"Tenant '{tenant_slug}' does not exist.")
            return 1
        role = Role(tenant_id=tenant.id, name=name, description=description)
        try:
            session.add(role)
            session.flush()
            session.add_all(
                RoleScope(role_id=role.id, tenant_id=tenant.id, scope=scope.value)
                for scope in scopes
            )
            session.commit()
        except IntegrityError as exc:
            session.rollback()
            print(f"Could not create role: {exc.orig}")
            return 1
    print(f"Created role '{name}' in '{tenant_slug}' with {len(scopes)} scopes.")
    return 0


def assign_role(tenant_slug: str, email: str, role_name: str) -> int:
    with get_admin_session_factory()() as session:
        tenant = _find_tenant(session, tenant_slug)
        if tenant is None:
            print(f"Tenant '{tenant_slug}' does not exist.")
            return 1
        user = session.scalars(
            select(User).where(User.tenant_id == tenant.id, User.email == email.strip().lower())
        ).one_or_none()
        role = session.scalars(
            select(Role).where(Role.tenant_id == tenant.id, Role.name == role_name)
        ).one_or_none()
        if user is None or role is None:
            print("User or role not found in that tenant.")
            return 1
        session.add(UserRole(user_id=user.id, role_id=role.id, tenant_id=tenant.id))
        try:
            session.commit()
        except IntegrityError as exc:
            session.rollback()
            print(f"Could not assign role: {exc.orig}")
            return 1
    print(f"Assigned role '{role_name}' to '{email.strip().lower()}' in '{tenant_slug}'.")
    return 0


def list_scopes() -> int:
    for scope in Scope:
        print(scope.value)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="contextgate.cli")
    commands = parser.add_subparsers(dest="command", required=True)

    keys = commands.add_parser("generate-keys", help="Create the JWT signing key pair.")
    keys.add_argument("--force", action="store_true", help="Replace existing key files.")

    tenant = commands.add_parser("create-tenant", help="Create a tenant.")
    tenant.add_argument("--name", required=True)
    tenant.add_argument("--slug", required=True)

    user = commands.add_parser("create-user", help="Create a user inside an existing tenant.")
    user.add_argument("--tenant-slug", required=True)
    user.add_argument("--email", required=True)
    user.add_argument("--full-name", required=True)
    user.add_argument("--password", required=True, help="Development use only.")

    role = commands.add_parser("create-role", help="Create a role with scopes in a tenant.")
    role.add_argument("--tenant-slug", required=True)
    role.add_argument("--name", required=True)
    role.add_argument("--scopes", required=True, help="Comma-separated, e.g. documents:read,search:query")
    role.add_argument("--description")

    assign = commands.add_parser("assign-role", help="Give a user a role.")
    assign.add_argument("--tenant-slug", required=True)
    assign.add_argument("--email", required=True)
    assign.add_argument("--role", required=True)

    commands.add_parser("list-scopes", help="Print every valid scope.")

    args = parser.parse_args(argv)
    if args.command == "generate-keys":
        return generate_keys(args.force)
    if args.command == "create-tenant":
        return create_tenant(args.name, args.slug)
    if args.command == "create-user":
        return create_user(args.tenant_slug, args.email, args.full_name, args.password)
    if args.command == "create-role":
        return create_role(args.tenant_slug, args.name, args.scopes, args.description)
    if args.command == "assign-role":
        return assign_role(args.tenant_slug, args.email, args.role)
    return list_scopes()


if __name__ == "__main__":
    sys.exit(main())
