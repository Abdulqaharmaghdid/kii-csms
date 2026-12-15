import secrets
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import PasswordReset, User
from ..schemas import ResetResolveIn, UserCreateIn, UserUpdateIn
from ..security import hash_secret, normalize_answer, permission_user
from ..serializers import reset_out, user_out
from ..services.activity import audit, notify, notify_admins

router = APIRouter(prefix="/api", tags=["users"])


@router.get("/users")
def list_users(_: User = Depends(permission_user("accounts")), db: Session = Depends(get_db)):
    return [user_out(u) for u in db.scalars(select(User).order_by(User.created_at.desc()))]


@router.post("/users")
def create_user(data: UserCreateIn, me: User = Depends(permission_user("accounts")), db: Session = Depends(get_db)):
    if data.role not in ("user", "admin"):
        raise HTTPException(400, "Role must be user or admin")
    if not me.is_admin and (data.role == "admin" or data.permissions):
        raise HTTPException(403, "Only full administrators can grant administrator roles or permissions")
    if db.scalar(select(User).where(func.lower(User.username) == data.username.strip().lower())):
        raise HTTPException(409, "An account with this email already exists")
    u = User(full_name=data.full_name.strip(), username=data.username.strip().lower(),
             password_hash=hash_secret(data.password), role=data.role, department=data.department,
             phone=data.phone, recovery_question=data.recovery_question,
             recovery_answer_hash=hash_secret(normalize_answer(data.recovery_answer)) if data.recovery_answer else "",
             permissions=",".join(sorted(set(data.permissions))), created_by_id=me.id, must_change_password=True)
    db.add(u)
    db.flush()
    audit(db, "account", "created", f"{me.full_name} created {u.role} account {u.full_name} ({u.username})", me)
    notify_admins(db, f"New {u.role} account created",
                  f"{me.full_name} created {u.role} account {u.full_name} <{u.username}> on "
                  f"{datetime.now():%Y-%m-%d %H:%M}.", kind="account", ref_type="user", ref_id=u.id, exclude=me)
    notify(db, [u], "Welcome to KII Central Store", "Your account is ready. You can now request items from the store.",
           kind="account")
    db.commit()
    return user_out(u)


@router.put("/users/{user_id}")
def update_user(user_id: int, data: UserUpdateIn, me: User = Depends(permission_user("accounts")), db: Session = Depends(get_db)):
    u = db.get(User, user_id)
    if not u:
        raise HTTPException(404, "Account not found")
    changes = []
    payload = data.model_dump(exclude_none=True)
    pwd = payload.pop("new_password", None)
    if u.id == me.id and (payload.get("is_active") is False or payload.get("role") == "user"):
        raise HTTPException(400, "You cannot deactivate or demote your own account")
    if not me.is_admin:
        if u.id == me.id or u.is_admin or "role" in payload or "permissions" in payload:
            raise HTTPException(403, "Only full administrators can change administrator accounts, roles or permissions")
    for k, v in payload.items():
        if k == "permissions":
            v = ",".join(sorted(set(v)))
        if getattr(u, k) != v:
            changes.append(f"{k} → {v}")
            setattr(u, k, v)
    if pwd:
        u.password_hash = hash_secret(pwd)
        u.must_change_password = True
        u.token_version += 1
        changes.append("password reset")
    if changes:
        audit(db, "account", "updated", f"{me.full_name} updated {u.full_name}: {', '.join(changes)}", me)
        if "is_active → True" in changes:
            notify(db, [u], "Account activated", "Your account has been activated. Welcome aboard!", kind="account")
    db.commit()
    return user_out(u)


@router.delete("/users/{user_id}")
def delete_user(user_id: int, me: User = Depends(permission_user("accounts")), db: Session = Depends(get_db)):
    """Safely remove access while preserving financial/inventory history.

    Historical requests must keep their user row for referential integrity, so
    deletion is implemented as irreversible anonymisation plus deactivation.
    """
    u = db.get(User, user_id)
    if not u:
        raise HTTPException(404, "Account not found")
    if u.id == me.id:
        raise HTTPException(400, "You cannot delete your own account")
    if u.is_admin and not me.is_admin:
        raise HTTPException(403, "Only full administrators can remove administrator accounts")
    if u.is_admin:
        admins_left = db.scalar(select(func.count()).select_from(User).where(User.role == "admin", User.is_active.is_(True))) or 0
        if u.is_active and admins_left <= 1:
            raise HTTPException(400, "The system must keep at least one active administrator")
    original = f"{u.full_name} ({u.username})"
    u.username = f"deleted-user-{u.id}@deleted.invalid"
    u.full_name = "Deleted user"
    u.department = ""
    u.phone = ""
    u.recovery_question = ""
    u.recovery_answer_hash = ""
    u.password_hash = hash_secret(secrets.token_urlsafe(24))
    u.role = "user"
    u.permissions = ""
    u.is_active = False
    u.must_change_password = False
    u.token_version += 1
    audit(db, "account", "deleted", f"{me.full_name} deleted/anonymised account {original}", me)
    db.commit()
    return {"ok": True, "anonymised": True}


@router.get("/password-resets")
def list_resets(me: User = Depends(permission_user("accounts")), db: Session = Depends(get_db)):
    rows = db.scalars(select(PasswordReset).order_by(PasswordReset.created_at.desc()))
    return [reset_out(r) for r in rows]


@router.post("/password-resets/{reset_id}/resolve")
def resolve_reset(reset_id: int, data: ResetResolveIn, me: User = Depends(permission_user("accounts")), db: Session = Depends(get_db)):
    pr = db.get(PasswordReset, reset_id)
    if not pr or pr.status != "open":
        raise HTTPException(404, "Request not found or already handled")
    if not pr.user:
        raise HTTPException(400, "This request does not belong to an existing account")
    if pr.user.is_admin and not me.is_admin:
        raise HTTPException(403, "Only full administrators can reset administrator passwords")
    pr.user.password_hash = hash_secret(data.new_password)
    pr.user.must_change_password = True
    pr.user.token_version += 1
    pr.status = "resolved"
    pr.resolved_at = datetime.now()
    audit(db, "account", "password_reset", f"{me.full_name} reset the password of {pr.user.full_name}", me)
    notify(db, [pr.user], "Password was reset", f"{me.full_name} set a new password for your account. "
           "Please change it from Account → Security after signing in.", kind="password")
    db.commit()
    return {"ok": True}


@router.post("/password-resets/{reset_id}/dismiss")
def dismiss_reset(reset_id: int, me: User = Depends(permission_user("accounts")), db: Session = Depends(get_db)):
    pr = db.get(PasswordReset, reset_id)
    if not pr:
        raise HTTPException(404, "Request not found")
    pr.status = "dismissed"
    pr.resolved_at = datetime.now()
    audit(db, "account", "password_reset_dismissed", f"{me.full_name} dismissed reset request of {pr.username}", me)
    db.commit()
    return {"ok": True}
