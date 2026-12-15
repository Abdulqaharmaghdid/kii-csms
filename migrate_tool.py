"""Database migration helper.

Existing installations created before Alembic already contain the application
schema, so `stamp` records the baseline without rewriting data.  New empty
databases can use `upgrade` to build the schema through migrations.
"""
import sys

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect

from server.database import engine


def main() -> int:
    cfg = Config("alembic.ini")
    action = sys.argv[1] if len(sys.argv) > 1 else "upgrade"
    if action == "stamp-existing":
        tables = set(inspect(engine).get_table_names())
        if "alembic_version" not in tables and "users" in tables:
            command.stamp(cfg, "head")
            print("Existing database stamped at the current Alembic baseline.")
        else:
            print("Nothing to stamp.")
        return 0
    if action == "upgrade":
        command.upgrade(cfg, "head")
        print("Database upgraded.")
        return 0
    print("Usage: python migrate_tool.py [upgrade|stamp-existing]")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
