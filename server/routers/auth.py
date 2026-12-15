from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import PasswordReset, User
from ..schemas import ForgotIn, LoginIn, PasswordIn, ProfileIn, RecoveryIn, RegisterIn
from ..security import create_token, current_user, hash_secret, normalize_answer, verify_secret
from ..serializers import user_out
from ..seed import cleanup_temporary_credential_files
from ..services.activity import admins, audit, notify, notify_admins

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _find(db: Session, username: str) -> User | None:
    return db.scalar(select(User).where(func.lower(User.username) == username.strip().lower()))


@router.post("/login")
def login(data: LoginIn, request: Request, db: Session = Depends(get_db)):
    user = _find(db, data.username)
    ip = request.client.host if request.client else "unknown"
    if not user or not verify_secret(data.password, user.password_hash):
        audit(db, "account", "login_failed", f"Failed sign-in attempt for {data.username.strip().lower()}", user,
              f"IP: {ip} · device: {data.device}")
        db.commit()
        raise HTTPException(401, "Incorrect email or password")
    if not user.is_active:
        audit(db, "account", "login_inactive", f"Inactive account sign-in attempt for {user.username}", user,
              f"IP: {ip} · device: {data.device}")
        db.commit()
        raise HTTPException(403, "Your account is waiting for administrator activation")
    user.last_login = datetime.now()
    audit(db, "account", "login", f"{user.full_name} signed in", user, f"IP: {ip} · device: {data.device}")
    db.commit()
    return {"token": create_token(user), "user": user_out(user)}


@router.post("/register")
def register(data: RegisterIn, db: Session = Depends(get_db)):
    if _find(db, data.username):
        raise HTTPException(409, "An account with this email already exists")
    user = User(full_name=data.full_name.strip(), username=data.username.strip().lower(),
                password_hash=hash_secret(data.password), role="user", department=data.department,
                phone=data.phone, recovery_question=data.recovery_question,
                recovery_answer_hash=hash_secret(normalize_answer(data.recovery_answer)) if data.recovery_answer else "",
                is_active=False)
    db.add(user)
    db.flush()
    audit(db, "account", "registered", f"{user.full_name} ({user.username}) registered — awaiting activation", user)
    notify_admins(db, "New registration awaiting approval",
                  f"{user.full_name} <{user.username}> registered from the welcome screen"
                  f"{' · ' + user.department if user.department else ''}. Activate the account in Accounts.",
                  kind="account", ref_type="user", ref_id=user.id)
    db.commit()
    return {"ok": True, "message": "Registration received. An administrator will activate your account."}


@router.get("/admins")
def list_admins(db: Session = Depends(get_db)):
    # The unauthenticated recovery flow only needs a display name; do not expose login usernames.
    return [{"id": a.id, "full_name": a.full_name} for a in admins(db)]


@router.post("/forgot")
def forgot(data: ForgotIn, db: Session = Depends(get_db)):
    admin = db.get(User, data.admin_id)
    if not admin or not admin.is_admin:
        raise HTTPException(400, "Please choose a valid administrator")
    user = _find(db, data.username)
    matches = bool(user and verify_secret(normalize_answer(data.recovery_answer), user.recovery_answer_hash))
    q_matches = bool(user and normalize_answer(data.recovery_question) == normalize_answer(user.recovery_question))
    pr = PasswordReset(username=data.username.strip().lower(), user_id=user.id if user else None,
                       admin_id=admin.id, question=data.recovery_question,
                       answer_matches=matches and q_matches, note=data.note)
    db.add(pr)
    db.flush()
    verdict = ("✔ Recovery question and answer MATCH the account." if pr.answer_matches
               else "✘ Recovery details do NOT match — verify identity before resetting." if user
               else "✘ No account exists with this email.")
    notify(db, [admin], "Password reset request",
           f"{data.username} asked you to reset their password.\n{verdict}"
           f"{chr(10) + 'Note: ' + data.note if data.note else ''}",
           kind="password", ref_type="password_reset", ref_id=pr.id)
    audit(db, "account", "password_reset_requested", f"Password reset requested for {data.username} → {admin.full_name}",
          user)
    db.commit()
    return {"ok": True, "message": f"Your request was sent to {admin.full_name}."}


@router.get("/me")
def me(user: User = Depends(current_user)):
    return user_out(user)


@router.put("/me")
def update_me(data: ProfileIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    for k, v in data.model_dump(exclude_none=True).items():
        setattr(user, k, v.strip() if isinstance(v, str) else v)
    audit(db, "account", "profile_updated", f"{user.full_name} updated their profile", user)
    db.commit()
    return user_out(user)


@router.put("/me/password")
def change_password(data: PasswordIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not verify_secret(data.current_password, user.password_hash):
        raise HTTPException(400, "Current password is incorrect")
    user.password_hash = hash_secret(data.new_password)
    user.must_change_password = False
    user.token_version += 1
    audit(db, "account", "password_changed", f"{user.full_name} changed their password", user)
    db.commit()
    cleanup_temporary_credential_files(db)
    db.commit()
    return {"ok": True, "token": create_token(user)}


@router.put("/me/recovery")
def change_recovery(data: RecoveryIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not verify_secret(data.current_password, user.password_hash):
        raise HTTPException(400, "Current password is incorrect")
    user.recovery_question = data.recovery_question.strip()
    user.recovery_answer_hash = hash_secret(normalize_answer(data.recovery_answer))
    audit(db, "account", "recovery_changed", f"{user.full_name} updated recovery question", user)
    db.commit()
    return {"ok": True}
