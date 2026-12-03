# ContextGate

A multi-tenant, permission-aware Retrieval-Augmented Generation (RAG) platform exposed
through an authenticated Model Context Protocol (MCP) server.

Users can retrieve and receive answers only from documents allowed by their tenant,
identity, roles, document-level ACLs and granted scopes. PostgreSQL Row-Level Security
enforces tenant isolation inside the database itself. All data in this project is
synthetic.

## Status

| Phase | Scope                                                             | State   |
| ----- | ----------------------------------------------------------------- | ------- |
| 0     | Environment and foundations                                       | Done    |
| 1     | Database, authentication, RBAC, multi-tenancy, Row-Level Security | Done    |
| 2     | Document ingestion pipeline                                       | Next    |
| 3     | Chunking, embeddings, vector indexing                             | Planned |
| 4     | Hybrid retrieval (vector + keyword + RRF)                         | Planned |
| 5     | Query enhancement, reranking, grounded generation                 | Planned |
| 6     | Evaluation framework                                              | Planned |
| 7     | Caching, rate limiting, prompt-injection defence, audit log       | Planned |
| 8     | MCP server                                                        | Planned |
| 9     | Observability, hardening, load testing                            | Planned |
| 10    | Production deployment and release                                 | Planned |

## Tech stack

Python 3.12, uv, FastAPI, PostgreSQL 18 with pgvector, SQLAlchemy 2.x, Alembic, Redis,
Celery (planned), PyJWT, Argon2, Docker Compose, pytest.

## Requirements

- Git
- [uv](https://docs.astral.sh/uv/) (installs Python 3.12 for you)
- Docker Desktop

## Local setup

1.  Create your local settings file, then edit the passwords in `.env`:

    cp .env.example .env

2.  Start PostgreSQL and Redis, and wait until both show `healthy`:

    docker compose up -d
    docker compose ps

3.  Install the locked dependencies:

    uv sync

4.  Create the JWT signing keys (stored in `keys/`, which is never committed):

    uv run python -m contextgate.cli generate-keys

5.  Create the database schema. This also creates the restricted application role and
    enables Row-Level Security:

        uv run alembic upgrade head

6.  Start the API:

        uv run uvicorn contextgate.api.main:app --reload

    Open http://127.0.0.1:8000/docs for the interactive API documentation.

## Seed development data

Two tenants with roles and users, for local testing only. The passwords below are
development values and must never be reused anywhere else.

```
uv run python -m contextgate.cli create-tenant --name "Acme Hospital" --slug acme-hospital
uv run python -m contextgate.cli create-tenant --name "Beta Clinic" --slug beta-clinic

uv run python -m contextgate.cli create-role --tenant-slug acme-hospital --name tenant_admin --scopes users:read,users:manage,roles:manage,documents:read,documents:write,documents:delete,search:query,answer:ask,audit:read
uv run python -m contextgate.cli create-role --tenant-slug acme-hospital --name doctor --scopes documents:read,search:query,answer:ask
uv run python -m contextgate.cli create-role --tenant-slug acme-hospital --name billing_clerk --scopes search:query
uv run python -m contextgate.cli create-role --tenant-slug beta-clinic --name tenant_admin --scopes users:read,users:manage,roles:manage,documents:read,documents:write,documents:delete,search:query,answer:ask,audit:read

uv run python -m contextgate.cli create-user --tenant-slug acme-hospital --email admin@acme.test --full-name "Acme Admin" --password 'Admin-Acme-2026!'
uv run python -m contextgate.cli create-user --tenant-slug acme-hospital --email doctor@acme.test --full-name "Dr. Asha Rao" --password 'Acme-Doctor-2026!'
uv run python -m contextgate.cli create-user --tenant-slug acme-hospital --email clerk@acme.test --full-name "Acme Clerk" --password 'Clerk-Acme-2026!'
uv run python -m contextgate.cli create-user --tenant-slug acme-hospital --email nobody@acme.test --full-name "No Roles" --password 'Nobody-Acme-2026!'
uv run python -m contextgate.cli create-user --tenant-slug beta-clinic --email admin@beta.test --full-name "Beta Admin" --password 'Admin-Beta-2026!'
uv run python -m contextgate.cli create-user --tenant-slug beta-clinic --email doctor@acme.test --full-name "Dr. Meera Shah" --password 'Beta-Doctor-2026!'

uv run python -m contextgate.cli assign-role --tenant-slug acme-hospital --email admin@acme.test --role tenant_admin
uv run python -m contextgate.cli assign-role --tenant-slug acme-hospital --email doctor@acme.test --role doctor
uv run python -m contextgate.cli assign-role --tenant-slug acme-hospital --email clerk@acme.test --role billing_clerk
uv run python -m contextgate.cli assign-role --tenant-slug beta-clinic --email admin@beta.test --role tenant_admin
```

`nobody@acme.test` has no role on purpose: every protected route must deny it.

## API endpoints

| Method and path      | Access                         | Purpose                                                       |
| -------------------- | ------------------------------ | ------------------------------------------------------------- |
| `GET /health`        | public                         | Process health check                                          |
| `POST /auth/login`   | public                         | Tenant slug, email and password for access and refresh tokens |
| `POST /auth/refresh` | refresh token                  | Rotate the refresh token and get a new pair                   |
| `POST /auth/logout`  | refresh token                  | Revoke the login                                              |
| `GET /auth/me`       | Bearer token                   | Caller identity, roles and scopes                             |
| `GET /users`         | Bearer token with `users:read` | Users of the caller's own tenant                              |

## Security model (Phase 1)

- Passwords are hashed with Argon2id.
- Access tokens are short-lived JWTs signed with Ed25519 (EdDSA). Only the algorithm
  `EdDSA` is accepted.
- Refresh tokens are random, stored only as SHA-256 hashes, rotated on every use, and a
  reused token revokes its whole login family.
- Authorization is default-deny: a user with no role has no scope, and every protected
  route requires a named scope.
- Identity comes only from the verified token. Tenant ids, roles and scopes are never
  accepted from request arguments.
- PostgreSQL Row-Level Security isolates tenants. The application connects as a
  restricted role (not a superuser, no `BYPASSRLS`), and each transaction is scoped with
  a transaction-local tenant setting. Without it, queries return no rows.
- Secrets (`.env`, `keys/`) are never committed.

See `docs/architecture.md` and the decision records in `docs/adr/`.

## Project layout

```
src/contextgate/
  core/        settings, JSON logging, error classes
  db/          engines, sessions, tenant context, models, repositories, migrations
  auth/        passwords, JWT tokens, principal, scopes, schemas
  services/    business logic shared by REST and, later, MCP
  api/         FastAPI app, dependencies, routes
  cli.py       developer commands (keys, tenants, users, roles)
docs/          architecture overview and ADRs
```

## Developer commands

| Command                                        | Purpose                           |
| ---------------------------------------------- | --------------------------------- |
| `uv run alembic upgrade head`                  | Apply all migrations              |
| `uv run alembic downgrade -1`                  | Undo the latest migration         |
| `uv run alembic check`                         | Confirm models and database match |
| `uv run python -m contextgate.cli list-scopes` | Print every valid scope           |
| `docker compose down`                          | Stop services, keep data          |
| `docker compose down -v`                       | Stop services and delete all data |

## Troubleshooting

- PostgreSQL reads its password only when its volume is first created. If you change
  `POSTGRES_PASSWORD` later, run `docker compose down -v` and start again.
- The container publishes PostgreSQL on host port 5433, so a PostgreSQL already
  running on 5432 does not conflict.
