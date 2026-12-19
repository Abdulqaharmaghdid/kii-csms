import asyncio
import logging
import os
import smtplib
import socket
import time
from io import BytesIO
from pathlib import Path

import qrcode
from contextlib import asynccontextmanager
from email.message import EmailMessage
from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import IntegrityError

from . import __version__
from .config import APP_NAME, CORS_ORIGINS, DATA_DIR, ENABLE_DOCS, SMTP_FROM, SMTP_HOST, SMTP_PASSWORD, SMTP_PORT, SMTP_USERNAME
from .database import Base, SessionLocal, engine
from .migrations import migrate
from .models import User
from .routers import activity, auth, inventory, projects, requests, users
from .security import admin_user, current_user
from .logging_config import setup_logging
from .seed import harden_known_default_passwords, seed
from .services.api_i18n import translate_error
from .services.backup import backup_database

WEB_DIR = Path(__file__).resolve().parent / "web"


def lan_ip() -> str:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


_RATE_BUCKETS: dict[tuple[str, str], tuple[float, int]] = {}
_RATE_RULES = {
    "/api/auth/login": (8, 300),
    "/api/auth/register": (10, 3600),
    "/api/auth/forgot": (10, 3600),
}


def create_app() -> FastAPI:
    setup_logging()
    logging.getLogger(__name__).info("Starting %s v%s", APP_NAME, __version__)
    Base.metadata.create_all(engine)
    try:
        backup_database()
    except Exception:
        logging.exception("Pre-migration database backup failed")
    migrate(engine)
    with SessionLocal() as db:
        seed(db)
        harden_known_default_passwords(db)
    try:
        backup_database()
    except Exception:
        logging.exception("Automatic database backup failed")

    docs_url = "/api/docs" if ENABLE_DOCS else None
    openapi_url = "/api/openapi.json" if ENABLE_DOCS else None
    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        async def backup_loop():
            while True:
                await asyncio.sleep(24 * 60 * 60)
                try:
                    await asyncio.to_thread(backup_database)
                except Exception:
                    logging.exception("Scheduled database backup failed")

        task = asyncio.create_task(backup_loop())
        try:
            yield
        finally:
            task.cancel()

    app = FastAPI(title=APP_NAME, version=__version__, docs_url=docs_url, openapi_url=openapi_url, lifespan=lifespan)
    if CORS_ORIGINS:
        app.add_middleware(CORSMiddleware, allow_origins=CORS_ORIGINS, allow_methods=["GET", "POST", "PUT", "DELETE"],
                           allow_headers=["Authorization", "Content-Type"], allow_credentials=False)

    @app.exception_handler(HTTPException)
    async def localized_http_exception(request: Request, exc: HTTPException):
        detail = translate_error(exc.detail, request.headers.get("authorization"))
        return JSONResponse({"detail": detail}, status_code=exc.status_code, headers=getattr(exc, "headers", None))

    @app.middleware("http")
    async def security_and_rate_limit(request: Request, call_next):
        path = request.url.path
        try:
            content_length = int(request.headers.get("content-length", "0"))
        except ValueError:
            content_length = 0
        if content_length > 1_000_000:
            return JSONResponse({"detail": "Request is too large"}, status_code=413)
        if (request.method in {"POST", "PUT", "PATCH", "DELETE"} and "content-length" not in request.headers
                and request.headers.get("transfer-encoding", "").lower() == "chunked"):
            return JSONResponse({"detail": "Content-Length is required for API requests"}, status_code=411)
        if len(_RATE_BUCKETS) > 10_000:
            now_for_sweep = time.monotonic()
            for stale_key, (stale_reset, _) in list(_RATE_BUCKETS.items()):
                if stale_reset < now_for_sweep:
                    _RATE_BUCKETS.pop(stale_key, None)
        if request.method == "POST" and path in _RATE_RULES:
            limit, window = _RATE_RULES[path]
            ip = request.client.host if request.client else "unknown"
            key = (path, ip)
            now = time.monotonic()
            reset, count = _RATE_BUCKETS.get(key, (now + window, 0))
            if now >= reset:
                reset, count = now + window, 0
            if count >= limit:
                return JSONResponse({"detail": "Too many attempts. Please wait a few minutes and try again."}, status_code=429)
            _RATE_BUCKETS[key] = (reset, count + 1)
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        response.headers.setdefault("Permissions-Policy", "camera=(self), microphone=(), geolocation=()")
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; object-src 'none'; "
            "img-src 'self' data: blob:; font-src 'self'; connect-src 'self'; worker-src 'self'; "
            "manifest-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'")
        if request.url.scheme == "https":
            response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
        return response

    @app.exception_handler(IntegrityError)
    def integrity_error_handler(_request: Request, _exc: IntegrityError):
        return JSONResponse({"detail": "The operation conflicts with existing data. Please check the values and try again."},
                            status_code=409)

    for r in (auth, users, inventory, requests, projects, activity):
        app.include_router(r.router)

    @app.get("/api/health")
    def health():
        return {"ok": True, "app": APP_NAME, "version": __version__}

    @app.get("/api/server-info")
    def server_info(_: User = Depends(current_user)):
        ip = lan_ip()
        http_port = os.environ.get("KII_HTTP_PORT", "8000")
        https_port = os.environ.get("KII_HTTPS_PORT", "")
        return {"lan_ip": ip, "http_url": f"http://localhost:{http_port}",
                "https_url": f"https://{ip}:{https_port}" if https_port else "", "version": __version__}

    @app.post("/api/backup")
    def manual_backup(_: User = Depends(admin_user)):
        path = backup_database()
        if not path:
            return {"ok": False, "message": "Automatic backups are currently available for SQLite only"}
        return {"ok": True, "file": path.name}

    @app.get("/api/backup/download")
    def download_backup(_: User = Depends(admin_user)):
        backup_dir = DATA_DIR / "backups"
        backups = sorted(backup_dir.glob("kii_store-*.db.enc"), key=lambda f: f.stat().st_mtime, reverse=True)
        if not backups:
            raise HTTPException(404, "No backup has been created yet")
        return FileResponse(backups[0], filename=backups[0].name, media_type="application/octet-stream")

    @app.post("/api/test-email")
    def test_email(user: User = Depends(admin_user)):
        if not (SMTP_HOST and SMTP_FROM):
            raise HTTPException(400, "Email (SMTP) is not configured on the server")
        if "@" not in user.username:
            raise HTTPException(400, "Your account username is not an email address")
        msg = EmailMessage()
        msg["From"] = SMTP_FROM
        msg["To"] = user.username
        msg["Subject"] = "KII Store: test notification"
        msg.set_content("Email notifications are configured correctly. You will receive password-reset and low-stock alerts at this address.")
        try:
            with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=10) as smtp:
                smtp.starttls()
                if SMTP_USERNAME:
                    smtp.login(SMTP_USERNAME, SMTP_PASSWORD or "")
                smtp.send_message(msg)
        except Exception as exc:
            raise HTTPException(502, f"SMTP send failed: {exc}")
        return {"ok": True, "to": user.username}

    @app.get("/api/qr.png")
    def qr_png(data: str = Query(..., max_length=500)):
        img = qrcode.make(data, border=2, box_size=8)
        buf = BytesIO()
        img.save(buf, "PNG")
        return Response(buf.getvalue(), media_type="image/png")

    @app.get("/sw.js", include_in_schema=False)
    def service_worker():
        return FileResponse(WEB_DIR / "sw.js", media_type="text/javascript",
                            headers={"Service-Worker-Allowed": "/", "Cache-Control": "no-cache"})

    app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")
    return app


app = create_app()
