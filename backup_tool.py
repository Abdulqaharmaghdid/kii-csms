"""Create, list and restore encrypted KII Store database backups.

Examples:
    python backup_tool.py create
    python backup_tool.py list
    python backup_tool.py restore data/backups/kii_store-20261215-120000.db.enc
"""
import argparse
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path

from server.config import DATA_DIR
from server.services.backup import backup_database, decrypt_backup


def main() -> int:
    parser = argparse.ArgumentParser(description="Encrypted backup utility for KII Central Store")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("create")
    sub.add_parser("list")
    verify = sub.add_parser("verify")
    verify.add_argument("file", help="encrypted .db.enc backup file")
    restore = sub.add_parser("restore")
    restore.add_argument("file", help="encrypted .db.enc backup file")
    args = parser.parse_args()

    backup_dir = Path(DATA_DIR) / "backups"
    if args.command == "create":
        path = backup_database(encrypted=True)
        print(f"Encrypted backup created: {path}" if path else "Backup is available for SQLite only")
        return 0 if path else 1
    if args.command == "list":
        for path in sorted(backup_dir.glob("kii_store-*.db.enc"), key=lambda p: p.stat().st_mtime, reverse=True):
            print(f"{path}  {path.stat().st_size / 1024:.1f} KiB")
        return 0

    source = Path(args.file)
    if args.command == "verify":
        if not source.exists():
            print("Backup file not found", file=sys.stderr)
            return 1
        with tempfile.TemporaryDirectory() as td:
            decrypted = decrypt_backup(source, Path(td) / "backup.db")
            conn = sqlite3.connect(decrypted)
            try:
                result = conn.execute("PRAGMA integrity_check").fetchone()[0]
                tables = conn.execute("SELECT count(*) FROM sqlite_master WHERE type='table'").fetchone()[0]
            finally:
                conn.close()
        if result != "ok":
            print(f"Backup integrity check failed: {result}", file=sys.stderr)
            return 1
        print(f"Backup verified: SQLite integrity ok, {tables} tables")
        return 0
    database = Path(DATA_DIR) / "kii_store.db"
    if not source.exists():
        print("Backup file not found", file=sys.stderr)
        return 1
    print("Restore replaces the current database. Stop the server before continuing.")
    if input(f"Type RESTORE to replace {database}: ") != "RESTORE":
        print("Cancelled")
        return 2
    decrypted = decrypt_backup(source, database.with_suffix(".restore-decrypted"))
    safety = database.with_suffix(".before-restore")
    shutil.copy2(database, safety)
    decrypted.replace(database)
    print(f"Database restored. Previous copy saved as {safety}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
