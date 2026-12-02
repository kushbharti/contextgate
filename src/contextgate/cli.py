"""Developer commands: generate JWT keys and create tenants and users.

Run with ``uv run python -m contextgate.cli <command>``. These commands exist because
no user-management endpoints are available yet.
"""

import argparse
import sys

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from contextgate.auth.passwords import hash_password
from contextgate.core.config import get_settings
from contextgate.db.models import Tenant, User
from contextgate.db.session import get_session_factory

MIN_PASSWORD_LENGTH = 12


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
    with get_session_factory()() as session:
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
    with get_session_factory()() as session:
        tenant = session.scalars(select(Tenant).where(Tenant.slug == tenant_slug)).one_or_none()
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

    args = parser.parse_args(argv)
    if args.command == "generate-keys":
        return generate_keys(args.force)
    if args.command == "create-tenant":
        return create_tenant(args.name, args.slug)
    return create_user(args.tenant_slug, args.email, args.full_name, args.password)


if __name__ == "__main__":
    sys.exit(main())
