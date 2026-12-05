"""Developer command: parse one uploaded version.

Usage:  uv run python -m contextgate.ingestion.process <version_id>

It uses the admin connection, so it is for development only. The background worker in
Task 2.5 calls the same service with a tenant-scoped session.
"""

import sys
import uuid

from contextgate.core.errors import AppError
from contextgate.db.session import get_admin_session_factory
from contextgate.services import ingestion_service
from contextgate.storage.local import get_storage


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("Usage: python -m contextgate.ingestion.process <version_id>")
        return 2
    try:
        version_id = uuid.UUID(argv[1])
    except ValueError:
        print("That is not a valid version id.")
        return 2

    with get_admin_session_factory()() as session:
        try:
            version = ingestion_service.process_version(
                session, get_storage(), version_id=version_id
            )
        except AppError as exc:
            print(exc.message)
            return 1

    line = f"{version.filename}: {version.status}"
    if version.error_message:
        line += f" ({version.error_message})"
    print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))