"""Local emergency password reset for KII Central Store.

Run on the server computer, for example:

    python reset_password.py admin@kii.krd

The generated temporary password is printed once and is not written to disk.
The user must change it at first sign-in.
"""
import argparse
import getpass
import secrets
import sys
from pathlib import Path

from server.database import SessionLocal
from server.models import AuditLog, User
from server.security import hash_secret
from server.config import DATA_DIR
from sqlalchemy import func, select


def main() -> int:
    parser = argparse.ArgumentParser(description="Reset a KII Central Store account password locally")
    parser.add_argument("username", help="account email/username to reset")
    parser.add_argument("--password", action="store_true", help="type a temporary password instead of generating one")
    parser.add_argument("--clear-legacy-file", action="store_true",
                        help="delete data/LEGACY_ROTATED_PASSWORDS.txt after the reset")
    args = parser.parse_args()

    if args.password:
        temporary = getpass.getpass("Temporary password (not echoed): ")
        confirm = getpass.getpass("Repeat temporary password: ")
        if temporary != confirm:
            print("Passwords do not match", file=sys.stderr)
            return 2
    else:
        temporary = secrets.token_urlsafe(14)

    if len(temporary) < 12 or not any(c.isalpha() for c in temporary) or not any(c.isdigit() for c in temporary):
        print("Temporary password must be at least 12 characters and contain letters and numbers", file=sys.stderr)
        return 2

    with SessionLocal() as db:
        user = db.scalar(select(User).where(func.lower(User.username) == args.username.strip().lower()))
        if not user:
            print("User not found", file=sys.stderr)
            return 1
        user.password_hash = hash_secret(temporary)
        user.must_change_password = True
        user.token_version += 1
        db.add(AuditLog(category="account", action="local_password_reset",
                        summary=f"Local server operator reset password for {user.username}", actor_id=None))
        db.commit()

    if args.clear_legacy_file:
        try:
            (Path(DATA_DIR) / "LEGACY_ROTATED_PASSWORDS.txt").unlink(missing_ok=True)
        except OSError as exc:
            print(f"Warning: could not remove legacy credential file: {exc}", file=sys.stderr)

    print("\nPassword reset complete.")
    print("Username:", user.username)
    print("Temporary password:", temporary)
    print("\nCopy this password now. It is not stored anywhere. The user must change it after signing in.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
