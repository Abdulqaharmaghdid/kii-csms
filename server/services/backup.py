"""SQLite backup helpers, including encrypted backups suitable for offsite copies."""
import sqlite3
from datetime import datetime
from pathlib import Path

from cryptography.fernet import Fernet

from ..config import DATA_DIR
from ..database import engine

KEEP_BACKUPS = 10


def _backup_key() -> bytes:
    path = DATA_DIR / "backup_encryption.key"
    if not path.exists():
        path.write_bytes(Fernet.generate_key())
        try:
            path.chmod(0o600)
        except OSError:
            pass
    return path.read_bytes().strip()


def backup_database(encrypted: bool = True) -> Path | None:
    if engine.dialect.name != "sqlite":
        return None
    database = engine.url.database
    if not database or database == ":memory:" or not Path(database).exists():
        return None
    backup_dir = DATA_DIR / "backups"
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    raw_target = backup_dir / f"kii_store-{stamp}.db.tmp"
    source = sqlite3.connect(database)
    try:
        dest = sqlite3.connect(raw_target)
        try:
            source.backup(dest)
        finally:
            dest.close()
    finally:
        source.close()

    if not encrypted:
        target = raw_target.with_suffix("")  # type: ignore[assignment]
        raw_target.replace(target)
        _prune(backup_dir, "kii_store-*.db")
        return target

    target = backup_dir / f"kii_store-{stamp}.db.enc"
    target.write_bytes(Fernet(_backup_key()).encrypt(raw_target.read_bytes()))
    try:
        target.chmod(0o600)
    except OSError:
        pass
    raw_target.unlink(missing_ok=True)
    _prune(backup_dir, "kii_store-*.db.enc")
    return target


def _prune(backup_dir: Path, pattern: str) -> None:
    backups = sorted(backup_dir.glob(pattern), key=lambda p: p.stat().st_mtime, reverse=True)
    for old in backups[KEEP_BACKUPS:]:
        try:
            old.unlink()
        except OSError:
            pass


def decrypt_backup(encrypted_file: str | Path, output_file: str | Path) -> Path:
    source = Path(encrypted_file)
    target = Path(output_file)
    target.write_bytes(Fernet(_backup_key()).decrypt(source.read_bytes()))
    try:
        target.chmod(0o600)
    except OSError:
        pass
    return target
