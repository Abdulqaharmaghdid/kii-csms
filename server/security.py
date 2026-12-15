from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from .config import SECRET_KEY, TOKEN_TTL_HOURS
from .database import get_db
from .models import User

_bearer = HTTPBearer(auto_error=False)


def hash_secret(value: str) -> str:
    raw = value.encode()
    if len(raw) > 72:
        raise HTTPException(422, "Password is too long when encoded; use at most 72 bytes")
    return bcrypt.hashpw(raw, bcrypt.gensalt()).decode()


def verify_secret(value: str, hashed: str) -> bool:
    if not hashed:
        return False
    try:
        return bcrypt.checkpw(value.encode(), hashed.encode())
    except ValueError:
        return False


def normalize_answer(answer: str) -> str:
    return " ".join(answer.strip().lower().split())


def create_token(user: User) -> str:
    payload = {
        "sub": str(user.id),
        "role": user.role,
        "tv": user.token_version,
        "exp": datetime.now(timezone.utc) + timedelta(hours=TOKEN_TTL_HOURS),
    }
    return jwt.encode(payload, SECRET_KEY, algorithm="HS256")


def current_user(
    request: Request,
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> User:
    if creds is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")
    try:
        payload = jwt.decode(creds.credentials, SECRET_KEY, algorithms=["HS256"])
    except jwt.PyJWTError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session expired, please sign in again")
    user = db.get(User, int(payload["sub"]))
    if not user or not user.is_active or int(payload.get("tv", 1)) != user.token_version:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Account is not active or the session expired")
    if user.must_change_password and request.url.path not in {"/api/auth/me", "/api/auth/me/password"}:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Password change required before continuing")
    return user


def admin_user(user: User = Depends(current_user)) -> User:
    if not user.is_admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Administrator access required")
    return user


def permission_user(permission: str):
    """Allow administrators or users explicitly granted a granular permission."""
    def dependency(user: User = Depends(current_user)) -> User:
        if not user.is_admin and permission not in user.permission_set():
            raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have permission for this area")
        return user
    return dependency
