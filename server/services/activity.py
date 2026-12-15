"""Notifications and audit trail helpers."""
import logging
from typing import Iterable, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import AuditLog, Notification, User
from .i18n import localized_notification
try:
    from .escalation import escalate_notification
except Exception:  # escalation is optional and must never break notifications
    def escalate_notification(user, title, body, kind):
        return None


def audit(db: Session, category: str, action: str, summary: str, actor: Optional[User], details: str = ""):
    db.add(AuditLog(category=category, action=action, summary=summary, details=details,
                    actor_id=actor.id if actor else None))


def notify(db: Session, users: Iterable[User], title: str, body: str = "", kind: str = "info",
           ref_type: str = "", ref_id: Optional[int] = None):
    for u in users:
        local_title, local_body = localized_notification(getattr(u, "language", "en"), title, body)
        db.add(Notification(user_id=u.id, title=local_title, body=local_body, kind=kind, ref_type=ref_type, ref_id=ref_id))
        if kind in {"password", "stock"}:
            try:
                escalate_notification(u, local_title, local_body, kind)
            except Exception:
                logging.getLogger(__name__).exception("Notification escalation could not be started")


def admins(db: Session) -> list[User]:
    return list(db.scalars(select(User).where(User.role == "admin", User.is_active.is_(True))))


def regular_users(db: Session) -> list[User]:
    return list(db.scalars(select(User).where(User.role == "user", User.is_active.is_(True))))


def notify_admins(db: Session, title: str, body: str = "", kind: str = "info", ref_type: str = "",
                  ref_id: Optional[int] = None, exclude: Optional[User] = None):
    notify(db, [a for a in admins(db) if not exclude or a.id != exclude.id], title, body, kind, ref_type, ref_id)


def stamp(dt) -> str:
    return dt.strftime("%Y-%m-%d %H:%M") if dt else ""
