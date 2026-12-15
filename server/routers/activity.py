"""Notifications, history and dashboard endpoints."""
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import AuditLog, Category, Item, Notification, Project, StoreRequest, User
from ..security import current_user, permission_user
from ..serializers import notification_out, request_out, user_out
from ..services.activity import stamp

router = APIRouter(prefix="/api", tags=["activity"])


@router.get("/notifications")
def list_notifications(limit: int = Query(200, ge=1, le=500), me: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(Notification).where(Notification.user_id == me.id)
                      .order_by(Notification.created_at.desc(), Notification.id.desc()).limit(limit))
    return [notification_out(n) for n in rows]


@router.get("/notifications/unread")
def unread(me: User = Depends(current_user), db: Session = Depends(get_db)):
    count = db.scalar(select(func.count()).select_from(Notification)
                      .where(Notification.user_id == me.id, Notification.is_read.is_(False)))
    latest = db.scalar(select(Notification).where(Notification.user_id == me.id)
                       .order_by(Notification.id.desc()).limit(1))
    pq = select(func.count()).select_from(StoreRequest).where(StoreRequest.status == "pending")
    if not me.is_admin:
        pq = pq.where(StoreRequest.requester_id == me.id)
    return {"count": count, "latest_id": latest.id if latest else 0, "pending_requests": db.scalar(pq) or 0,
            "latest": notification_out(latest) if latest else None}


@router.post("/notifications/{nid}/read")
def mark_read(nid: int, me: User = Depends(current_user), db: Session = Depends(get_db)):
    n = db.get(Notification, nid)
    if not n or n.user_id != me.id:
        raise HTTPException(404, "Notification not found")
    n.is_read = True
    db.commit()
    return {"ok": True}


@router.post("/notifications/read-all")
def mark_all(me: User = Depends(current_user), db: Session = Depends(get_db)):
    db.execute(update(Notification).where(Notification.user_id == me.id).values(is_read=True))
    db.commit()
    return {"ok": True}


@router.delete("/notifications")
def clear_read(me: User = Depends(current_user), db: Session = Depends(get_db)):
    for n in db.scalars(select(Notification).where(Notification.user_id == me.id, Notification.is_read.is_(True))):
        db.delete(n)
    db.commit()
    return {"ok": True}


def _logs(db: Session, category: str, limit: int):
    rows = db.scalars(select(AuditLog).where(AuditLog.category == category)
                      .order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).limit(limit))
    return [{"id": a.id, "action": a.action, "summary": a.summary, "details": a.details,
             "by": a.actor.full_name if a.actor else "System", "at": stamp(a.created_at)} for a in rows]


@router.get("/history/inventory")
def inventory_history(limit: int = Query(1000, ge=1, le=5000), _: User = Depends(permission_user("history")), db: Session = Depends(get_db)):
    return _logs(db, "inventory", limit)


@router.get("/history/accounts")
def account_history(_: User = Depends(permission_user("history")), db: Session = Depends(get_db)):
    users = [user_out(u) for u in db.scalars(select(User).order_by(User.created_at.desc()))]
    return {"accounts": users, "events": _logs(db, "account", 1000)}


@router.get("/history/requests")
def request_history(me: User = Depends(current_user), db: Session = Depends(get_db)):
    stmt = select(StoreRequest).where(StoreRequest.status.in_(["approved", "rejected", "cancelled"]))
    if not me.is_admin:
        stmt = stmt.where(StoreRequest.requester_id == me.id)
    return [request_out(r, me.is_admin) for r in db.scalars(stmt.order_by(StoreRequest.decided_at.desc()))]


@router.get("/dashboard")
def dashboard(me: User = Depends(current_user), db: Session = Depends(get_db)):
    scalar = lambda stmt: db.scalar(stmt) or 0  # noqa: E731
    req_q = select(func.count()).select_from(StoreRequest)
    if not me.is_admin:
        req_q = req_q.where(StoreRequest.requester_id == me.id)
    today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    d = {
        "items": scalar(select(func.count()).select_from(Item)),
        "total_qty": scalar(select(func.sum(Item.qty))),
        "low_stock": scalar(select(func.count()).select_from(Item).where(Item.qty <= Item.min_qty)),
        "categories": scalar(select(func.count()).select_from(Category)),
        "projects": scalar(select(func.count()).select_from(Project).where(Project.status == "active")),
        "pending": scalar(req_q.where(StoreRequest.status == "pending")),
        "approved": scalar(req_q.where(StoreRequest.status == "approved")),
        "rejected": scalar(req_q.where(StoreRequest.status == "rejected")),
        "approved_today": scalar(req_q.where(StoreRequest.status == "approved", StoreRequest.decided_at >= today)),
        "unread": scalar(select(func.count()).select_from(Notification)
                         .where(Notification.user_id == me.id, Notification.is_read.is_(False))),
    }
    start = today - timedelta(days=13)
    created = db.execute(select(func.date(StoreRequest.created_at), func.count())
                         .where(StoreRequest.created_at >= start,
                                *( [] if me.is_admin else [StoreRequest.requester_id == me.id]))
                         .group_by(func.date(StoreRequest.created_at))).all()
    per_day = {str(k): v for k, v in created}
    d["trend"] = [{"day": (start + timedelta(days=i)).strftime("%d %b"),
                   "count": per_day.get((start + timedelta(days=i)).strftime("%Y-%m-%d"), 0)} for i in range(14)]
    cats = db.execute(select(Category.name, func.coalesce(func.sum(Item.qty), 0)).join(Item, isouter=True)
                      .group_by(Category.name).order_by(func.sum(Item.qty).desc()).limit(6)).all()
    d["by_category"] = [{"name": n, "qty": int(q)} for n, q in cats]
    if me.is_admin:
        d["stock_value"] = round(scalar(select(func.sum(Item.qty * Item.cost))), 2)
        d["users"] = scalar(select(func.count()).select_from(User).where(User.is_active.is_(True)))
        d["inactive_users"] = scalar(select(func.count()).select_from(User).where(User.is_active.is_(False)))
        d["recent"] = [{"text": a.summary, "at": stamp(a.created_at), "category": a.category}
                       for a in db.scalars(select(AuditLog).order_by(AuditLog.id.desc()).limit(8))]
    else:
        d["recent"] = [{"text": f"{r.code} · {r.status.title()} · {', '.join(l.item_name for l in r.lines)[:60]}",
                        "at": stamp(r.created_at), "category": "request"}
                       for r in db.scalars(select(StoreRequest).where(StoreRequest.requester_id == me.id)
                                           .order_by(StoreRequest.id.desc()).limit(8))]
    low = db.scalars(select(Item).where(Item.qty <= Item.min_qty).order_by(Item.qty).limit(6))
    d["low_items"] = [{"name": i.name, "part_number": i.part_number, "qty": i.qty, "min_qty": i.min_qty} for i in low]
    return d
