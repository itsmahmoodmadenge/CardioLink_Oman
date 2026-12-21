"""Apply least-privilege grants to the runtime DB role. Run after every migration.

Usage:  python -m app.db_grants            (role from CARDIOLINK_APP_DB_ROLE)
Connects with CARDIOLINK_MIGRATION_DATABASE_URL (schema owner). Idempotent.

The runtime role can read and write ordinary rows, but cannot run DDL, TRUNCATE, or
UPDATE/DELETE audit_logs. The audit trigger blocks those too; this is a second layer.
The role itself is created once by an administrator: infrastructure/sql/create_app_role.sql.
"""

import re
import sys

from sqlalchemy import create_engine, text

from app.core.config import get_settings


def grant_statements(role: str) -> list[str]:
    if not re.fullmatch(r"[a-z_][a-z0-9_]{0,62}", role):
        raise ValueError("Invalid role name")
    r = f'"{role}"'
    return [
        f"GRANT USAGE ON SCHEMA public TO {r}",
        f"REVOKE CREATE ON SCHEMA public FROM {r}",
        f"GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {r}",
        f"REVOKE TRUNCATE, REFERENCES, TRIGGER ON ALL TABLES IN SCHEMA public FROM {r}",
        f"GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO {r}",
        f"REVOKE UPDATE, DELETE ON audit_logs FROM {r}",
        f"REVOKE INSERT, UPDATE, DELETE ON alembic_version FROM {r}",
    ]


def apply(role: str, owner_url: str) -> None:
    engine = create_engine(owner_url)
    try:
        with engine.begin() as conn:
            for stmt in grant_statements(role):
                conn.execute(text(stmt))
    finally:
        engine.dispose()


def main() -> None:
    s = get_settings()
    if not s.app_db_role:
        sys.exit("CARDIOLINK_APP_DB_ROLE is not set; nothing to grant.")
    apply(s.app_db_role, s.migration_database_url or s.database_url)
    print(f"Grants applied to role {s.app_db_role}.")


if __name__ == "__main__":
    main()
