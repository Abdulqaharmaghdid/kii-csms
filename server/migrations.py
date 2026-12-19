"""Small idempotent schema migrations for existing SQLite installations.

New databases receive the complete schema from SQLAlchemy's ``create_all``.  The
statements below only add backwards-compatible nullable/defaulted columns to
installations created before those fields existed.
"""
from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine


_UNIQUE_INDEX_STATEMENTS = {
    "users": (
        "SELECT COUNT(*) FROM (SELECT lower(username) AS key_value FROM users GROUP BY key_value HAVING COUNT(*) > 1)",
        "CREATE UNIQUE INDEX IF NOT EXISTS ux_users_username_lower ON users(lower(username))",
    ),
    "categories": (
        "SELECT COUNT(*) FROM (SELECT lower(name) AS key_value FROM categories GROUP BY key_value HAVING COUNT(*) > 1)",
        "CREATE UNIQUE INDEX IF NOT EXISTS ux_categories_name_lower ON categories(lower(name))",
    ),
    "items": (
        "SELECT COUNT(*) FROM (SELECT lower(part_number) AS key_value FROM items GROUP BY key_value HAVING COUNT(*) > 1)",
        "CREATE UNIQUE INDEX IF NOT EXISTS ux_items_part_number_lower ON items(lower(part_number))",
    ),
    "projects": (
        "SELECT COUNT(*) FROM (SELECT upper(code) AS key_value FROM projects GROUP BY key_value HAVING COUNT(*) > 1)",
        "CREATE UNIQUE INDEX IF NOT EXISTS ux_projects_code_upper ON projects(upper(code))",
    ),
}


def _create_unique_index_if_clean(conn, table: str) -> None:
    """Create a case-insensitive unique index when legacy data permits it."""
    duplicate_sql, create_sql = _UNIQUE_INDEX_STATEMENTS[table]
    duplicate_count = conn.execute(text(duplicate_sql)).scalar() or 0
    if duplicate_count == 0:
        conn.execute(text(create_sql))


def _columns(conn, table: str) -> set[str]:
    return {c["name"] for c in inspect(conn).get_columns(table)}


def migrate(engine: Engine) -> None:
    if engine.dialect.name != "sqlite":
        return
    with engine.begin() as conn:
        tables = set(inspect(conn).get_table_names())
        if "users" in tables:
            cols = _columns(conn, "users")
            if "must_change_password" not in cols:
                conn.execute(text("ALTER TABLE users ADD COLUMN must_change_password BOOLEAN NOT NULL DEFAULT 0"))
            if "token_version" not in cols:
                conn.execute(text("ALTER TABLE users ADD COLUMN token_version INTEGER NOT NULL DEFAULT 1"))
            if "language" not in cols:
                conn.execute(text("ALTER TABLE users ADD COLUMN language VARCHAR(8) NOT NULL DEFAULT 'en'"))
            if "totp_secret" not in cols:
                conn.execute(text("ALTER TABLE users ADD COLUMN totp_secret VARCHAR(64) NOT NULL DEFAULT ''"))
            if "totp_enabled" not in cols:
                conn.execute(text("ALTER TABLE users ADD COLUMN totp_enabled BOOLEAN NOT NULL DEFAULT 0"))
            if "permissions" not in cols:
                conn.execute(text("ALTER TABLE users ADD COLUMN permissions VARCHAR(500) NOT NULL DEFAULT ''"))
        if "items" in tables:
            cols = _columns(conn, "items")
            if "cost_cents" not in cols:
                conn.execute(text("ALTER TABLE items ADD COLUMN cost_cents INTEGER NOT NULL DEFAULT 0"))
                if "cost" in cols:
                    conn.execute(text("UPDATE items SET cost_cents = CAST(round(cost * 100) AS INTEGER)"))
            if "photo_path" not in cols:
                conn.execute(text("ALTER TABLE items ADD COLUMN photo_path VARCHAR(300) NOT NULL DEFAULT ''"))
            if "cost" in cols:
                try:
                    conn.execute(text("ALTER TABLE items DROP COLUMN cost"))
                except Exception:
                    pass
        if "projects" in tables:
            cols = _columns(conn, "projects")
            if "budget_cents" not in cols:
                conn.execute(text("ALTER TABLE projects ADD COLUMN budget_cents INTEGER NOT NULL DEFAULT 0"))
                if "budget" in cols:
                    conn.execute(text("UPDATE projects SET budget_cents = CAST(round(budget * 100) AS INTEGER)"))
            if "budget" in _columns(conn, "projects"):
                try:
                    conn.execute(text("ALTER TABLE projects DROP COLUMN budget"))
                except Exception:
                    pass
        if "requests" in tables:
            cols = _columns(conn, "requests")
            if "kind" not in cols:
                conn.execute(text("ALTER TABLE requests ADD COLUMN kind VARCHAR(20) NOT NULL DEFAULT 'request'"))
        if "request_lines" in tables:
            cols = _columns(conn, "request_lines")
            if "project_id" not in cols:
                conn.execute(text("ALTER TABLE request_lines ADD COLUMN project_id INTEGER REFERENCES projects(id)"))
            if "rating" not in cols:
                conn.execute(text("ALTER TABLE request_lines ADD COLUMN rating INTEGER"))
            if "unit_cost_cents" not in cols:
                conn.execute(text("ALTER TABLE request_lines ADD COLUMN unit_cost_cents INTEGER NOT NULL DEFAULT 0"))
                if "unit_cost" in cols:
                    conn.execute(text("UPDATE request_lines SET unit_cost_cents = CAST(round(unit_cost * 100) AS INTEGER)"))
            if "unit_cost" in _columns(conn, "request_lines"):
                try:
                    conn.execute(text("ALTER TABLE request_lines DROP COLUMN unit_cost"))
                except Exception:
                    pass
        if "users" in tables:
            _create_unique_index_if_clean(conn, "users")
        if "categories" in tables:
            _create_unique_index_if_clean(conn, "categories")
        if "items" in tables:
            _create_unique_index_if_clean(conn, "items")
        if "projects" in tables:
            _create_unique_index_if_clean(conn, "projects")
