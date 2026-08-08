"""Apply all pending PostgreSQL migrations and report the schema version."""

from db import connection, init_db
from migrations import MIGRATIONS


def main() -> None:
    init_db()
    expected_version = max(MIGRATIONS)
    with connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT MAX(version) AS version FROM schema_migrations")
            row = cur.fetchone()
    applied_version = int(row["version"] or 0) if row else 0
    if applied_version != expected_version:
        raise RuntimeError(
            f"Database migration incomplete: expected {expected_version}, got {applied_version}"
        )
    print(f"Database schema is up to date at version {applied_version}")


if __name__ == "__main__":
    main()
