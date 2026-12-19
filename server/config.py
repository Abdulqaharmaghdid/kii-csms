import os
import secrets
from pathlib import Path

import sys

FROZEN = getattr(sys, "frozen", False)
BASE_DIR = Path(getattr(sys, "_MEIPASS", "")) if FROZEN else Path(__file__).resolve().parent.parent
_DEFAULT_DATA = Path(sys.executable).parent / "data" if FROZEN else BASE_DIR / "data"
DATA_DIR = Path(os.environ.get("KII_DATA_DIR", _DEFAULT_DATA))
DATA_DIR.mkdir(parents=True, exist_ok=True)
ASSETS_DIR = BASE_DIR / "assets"

DATABASE_URL = os.environ.get("KII_DATABASE_URL", f"sqlite:///{DATA_DIR / 'kii_store.db'}")
TOKEN_TTL_HOURS = int(os.environ.get("KII_TOKEN_TTL_HOURS", "12"))
SEED_DEMO = os.environ.get("KII_SEED_DEMO", "0") == "1"

DEFAULT_ADMIN_EMAIL = os.environ.get("KII_ADMIN_EMAIL", "admin@kii.krd")
DEFAULT_ADMIN_PASSWORD = os.environ.get("KII_ADMIN_PASSWORD")
ENABLE_DOCS = os.environ.get("KII_ENABLE_DOCS", "0") == "1"
CORS_ORIGINS = [o.strip() for o in os.environ.get("KII_CORS_ORIGINS", "").split(",") if o.strip()]
SMTP_HOST = os.environ.get("KII_SMTP_HOST", "")
SMTP_PORT = int(os.environ.get("KII_SMTP_PORT", "587"))
SMTP_USERNAME = os.environ.get("KII_SMTP_USERNAME", "")
SMTP_PASSWORD = os.environ.get("KII_SMTP_PASSWORD", "")
SMTP_FROM = os.environ.get("KII_SMTP_FROM", "")
TELEGRAM_TOKEN = os.environ.get("KII_TELEGRAM_TOKEN", "")
TELEGRAM_CHAT_ID = os.environ.get("KII_TELEGRAM_CHAT_ID", "")
RESEND_API_KEY = os.environ.get("KII_RESEND_API_KEY", "")
RESEND_FROM = os.environ.get("KII_RESEND_FROM", "KII Store <onboarding@resend.dev>")
EMAIL_WEBHOOK_URL = os.environ.get("KII_EMAIL_WEBHOOK_URL", "")
EMAIL_WEBHOOK_SECRET = os.environ.get("KII_EMAIL_WEBHOOK_SECRET", "")

ORG_NAME = "Kurdistan Innovation Institute"
APP_NAME = "KII Central Store Management System"
COPYRIGHT = "© Kurdistan Innovation Institute 2025 · v.3"


def _load_secret() -> str:
    env = os.environ.get("KII_SECRET")
    if env:
        return env
    path = DATA_DIR / "secret.key"
    if not path.exists():
        path.write_text(secrets.token_urlsafe(48))
        try:
            path.chmod(0o600)
        except OSError:
            pass
    return path.read_text().strip()


SECRET_KEY = _load_secret()
