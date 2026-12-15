"""Small SQLite backup helper used at startup and by the manual backup endpoint."""
import sqlite3
from datetime import datetime
from pathlib import Path

from ..config import DATA_DIR
from ..database import engine

KEEP_BACKUPS = 10


def backup_database() -> Path | None:
    if engine.dialect.name != "sqlite":
        return None
    database = engine.url.database
    if not database or database == ":memory:" or not Path(database).exists():
        return None
    backup_dir = DATA_DIR / "backups"
    backup_dir.mkdir(parents=True, exist_ok=True)
    target = backup_dir / f"kii_store-{datetime.now():%Y%m%d-%H%M%S}.db"
    source = sqlite3.connect(database)
    try:
        dest = sqlite3.connect(target)
        try:
            source.backup(dest)
        finally:
            dest.close()
    finally:
        source.close()
    backups = sorted(backup_dir.glob("kii_store-*.db"), key=lambda p: p.stat().st_mtime, reverse=True)
    for old in backups[KEEP_BACKUPS:]:
        try:
            old.unlink()
        except OSError:
            pass
    return target
