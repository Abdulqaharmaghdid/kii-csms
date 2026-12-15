"""case-insensitive unique indexes

Revision ID: 9d2c7f4a8b31
Revises: 88a7fa49214c
Create Date: 2026-12-15 12:20:00.000000
"""
from alembic import op


revision = '9d2c7f4a8b31'
down_revision = '88a7fa49214c'
branch_labels = None
depends_on = None

_INDEXES = (
    ("ux_users_username_lower", "users", "lower(username)"),
    ("ux_categories_name_lower", "categories", "lower(name)"),
    ("ux_items_part_number_lower", "items", "lower(part_number)"),
    ("ux_projects_code_upper", "projects", "upper(code)"),
)


def upgrade() -> None:
    for name, table, expression in _INDEXES:
        op.execute(f"CREATE UNIQUE INDEX IF NOT EXISTS {name} ON {table} ({expression})")


def downgrade() -> None:
    for name, _table, _expression in reversed(_INDEXES):
        op.execute(f"DROP INDEX IF EXISTS {name}")
