from datetime import datetime
import threading

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select, update
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Item, Project, RequestLine, StoreRequest, User
from ..schemas import DecisionIn, RequestIn
from ..security import current_user, permission_user
from ..serializers import request_out
from ..services.activity import audit, notify, notify_admins

router = APIRouter(prefix="/api/requests", tags=["requests"])

# SQLite deployments are deliberately single-process.  This process-local lock
# serializes the check-then-write portion of return creation and all stock
# approval decisions, preventing concurrent requests from over-reserving stock.
_INVENTORY_MOVEMENT_LOCK = threading.RLock()


def resolve_project(db: Session, project_id: int | None, project_code: str | None) -> Project | None:
    if project_id:
        p = db.get(Project, project_id)
        if not p:
            raise HTTPException(404, "Project not found")
        return p
    if project_code and project_code.strip():
        key = " ".join(project_code.strip().split())
        upper = key.upper()
        exact_code = db.scalar(select(Project).where(func.upper(Project.code) == upper))
        if exact_code:
            return exact_code
        name_matches = list(db.scalars(select(Project).where(func.upper(Project.name) == upper).limit(2)))
        if len(name_matches) > 1:
            raise HTTPException(400, f"More than one project is named '{key}'. Please scan or type the project ID instead.")
        if name_matches:
            return name_matches[0]
        raise HTTPException(404, f"Project '{key}' was not found. Ask an administrator to create it first.")
    return None


@router.get("")
def list_requests(scope: str = "pending", limit: int = Query(500, ge=1, le=1000),
                  me: User = Depends(current_user), db: Session = Depends(get_db)):
    if scope not in {"pending", "history", "mine", "all"}:
        raise HTTPException(400, "Scope must be pending, history, mine or all")
    stmt = select(StoreRequest).order_by(StoreRequest.created_at.desc(), StoreRequest.id.desc()).limit(limit)
    if not me.is_admin or scope == "mine":
        stmt = stmt.where(StoreRequest.requester_id == me.id)
    if scope == "pending":
        stmt = stmt.where(StoreRequest.status == "pending")
    elif scope == "history":
        stmt = stmt.where(StoreRequest.status.in_(["approved", "rejected", "cancelled"]))
    return [request_out(r, me.is_admin) for r in db.scalars(stmt)]


def _line_project(db: Session, cache: dict[str, Project], base: Project | None, value: str | None) -> Project | None:
    if not value or not value.strip():
        return base
    key = " ".join(value.strip().split()).upper()
    if key not in cache:
        project = resolve_project(db, None, key)
        if project:
            cache[key] = project
    return cache.get(key)


def _movement_sum(db: Session, user_id: int, item_id: int, project_id: int | None, kind: str, statuses: list[str]) -> int:
    line_project = func.coalesce(RequestLine.project_id, StoreRequest.project_id)
    project_filter = line_project.is_(None) if project_id is None else line_project == project_id
    value = db.scalar(
        select(func.coalesce(func.sum(RequestLine.qty), 0))
        .select_from(RequestLine)
        .join(StoreRequest, RequestLine.request_id == StoreRequest.id)
        .where(
            StoreRequest.requester_id == user_id,
            StoreRequest.kind == kind,
            StoreRequest.status.in_(statuses),
            RequestLine.item_id == item_id,
            project_filter,
        )
    )
    return int(value or 0)


def _outstanding_quantity(db: Session, user_id: int, item_id: int, project_id: int | None) -> int:
    issued = _movement_sum(db, user_id, item_id, project_id, "request", ["approved"])
    returned_or_pending = _movement_sum(db, user_id, item_id, project_id, "return", ["approved", "pending"])
    return max(0, issued - returned_or_pending)


def _approved_outstanding_quantity(db: Session, user_id: int, item_id: int, project_id: int | None) -> int:
    """Outstanding quantity using committed decisions only.

    Pending returns must not be subtracted when approving the return currently in
    flight; the pending-only check belongs to request creation.  This function is
    the final invariant enforced immediately before stock is added back.
    """
    issued = _movement_sum(db, user_id, item_id, project_id, "request", ["approved"])
    returned = _movement_sum(db, user_id, item_id, project_id, "return", ["approved"])
    return max(0, issued - returned)


@router.post("")
def create_request(data: RequestIn, me: User = Depends(current_user), db: Session = Depends(get_db)):
    if data.kind == "return":
        with _INVENTORY_MOVEMENT_LOCK:
            return _create_request(data, me, db)
    return _create_request(data, me, db)


def _create_request(data: RequestIn, me: User, db: Session):
    if data.kind == "return" and not data.note.strip():
        raise HTTPException(400, "Please provide a reason for the return")
    if data.kind == "return" and any(ln.rating is not None for ln in data.lines):
        raise HTTPException(400, "Ratings are only used when requesting items")

    approver = None
    if data.approver_id:
        approver = db.get(User, data.approver_id)
        if not approver or not approver.is_admin or not approver.is_active:
            raise HTTPException(400, "Selected approver is not an active administrator")

    base_project = resolve_project(db, data.project_id, data.project_code)
    project_cache: dict[str, Project] = {}
    grouped: dict[tuple[int, int, int | None], dict] = {}
    for ln in data.lines:
        it = db.get(Item, ln.item_id)
        if not it:
            raise HTTPException(404, f"Item #{ln.item_id} not found")
        project = _line_project(db, project_cache, base_project, ln.project_code)
        key = (it.id, project.id if project else 0, ln.rating if data.kind == "request" else None)
        if key not in grouped:
            grouped[key] = {"item": it, "project": project, "qty": 0, "rating": ln.rating if data.kind == "request" else None}
        grouped[key]["qty"] += ln.qty

    if data.kind == "return":
        for g in grouped.values():
            project = g["project"]
            project_id = project.id if project else None
            outstanding = _outstanding_quantity(db, me.id, g["item"].id, project_id)
            if g["qty"] > outstanding:
                raise HTTPException(
                    400,
                    f"Return quantity for {g['item'].name} exceeds the approved project quantity "
                    f"({outstanding} available to return)",
                )

    first_project = base_project or next((g["project"] for g in grouped.values() if g["project"]), None)
    req = StoreRequest(requester_id=me.id, approver_id=approver.id if approver else None,
                       project_id=first_project.id if first_project else None, note=data.note.strip(),
                       source=data.source, kind=data.kind)
    for g in grouped.values():
        it = g["item"]
        req.lines.append(RequestLine(item_id=it.id, part_number=it.part_number, item_name=it.name,
                                     location=it.location, qty=g["qty"], unit_cost=it.cost,
                                     project_id=g["project"].id if g["project"] else None,
                                     rating=g["rating"]))
    db.add(req)
    db.flush()

    action = "return" if data.kind == "return" else "request"
    detail = "\n".join(
        f"• {ln.item_name} ({ln.part_number}) × {ln.qty} — {ln.location}"
        f"{' · project ' + (ln.project.code if ln.project else first_project.code) if (ln.project or first_project) else ''}"
        f"{' · rating ' + str(ln.rating) + '/5' if ln.rating else ''}"
        for ln in req.lines)
    body = f"{me.full_name} submitted a {action} via {data.source.upper()}:\n{detail}"
    body += f"\n{'Return reason' if data.kind == 'return' else 'Note'}: {data.note}" if data.note else ""
    title = f"New {action} {req.code} awaiting your approval"
    if approver:
        notify(db, [approver], title, body, kind="request", ref_type="request", ref_id=req.id)
        notify_admins(db, f"New {action} {req.code}", body + f"\nPreferred approver: {approver.full_name}",
                      kind="request", ref_type="request", ref_id=req.id, exclude=approver)
    else:
        notify_admins(db, f"New {action} {req.code}", body, kind="request", ref_type="request", ref_id=req.id)
    notify(db, [me], f"{action.title()} {req.code} sent",
           f"Your {action} for {sum(ln.qty for ln in req.lines)} unit(s) was sent"
           f"{' to ' + approver.full_name if approver else ''}.", kind="request", ref_type="request", ref_id=req.id)
    audit(db, "request", f"{data.kind}_created", f"{me.full_name} created {req.code} ({len(req.lines)} line(s))", me, detail)
    db.commit()
    return request_out(req, me.is_admin)


def _request_or_404(db: Session, rid: int) -> StoreRequest:
    req = db.get(StoreRequest, rid)
    if not req:
        raise HTTPException(404, "Request not found")
    return req


def _claim_pending(db: Session, rid: int) -> StoreRequest:
    req = _request_or_404(db, rid)
    try:
        result = db.execute(update(StoreRequest).where(StoreRequest.id == rid, StoreRequest.status == "pending")
                            .values(status="approving"))
    except OperationalError:
        raise HTTPException(409, "This request is currently being processed. Please refresh and try again.")
    if result.rowcount != 1:
        raise HTTPException(409, f"Request already {req.status}")
    req.status = "approving"
    return req


@router.post("/{rid}/approve")
def approve(rid: int, data: DecisionIn, me: User = Depends(permission_user("approvals")), db: Session = Depends(get_db)):
    with _INVENTORY_MOVEMENT_LOCK:
        return _approve(rid, data, me, db)


def _approve(rid: int, data: DecisionIn, me: User, db: Session):
    req = _claim_pending(db, rid)
    is_return = req.kind == "return"
    for ln in req.lines:
        if not ln.item:
            raise HTTPException(409, f"{ln.item_name} no longer exists in inventory")
        before = ln.item.qty
        if is_return:
            line_project = ln.project or req.project
            project_id = line_project.id if line_project else None
            outstanding = _approved_outstanding_quantity(db, req.requester_id, ln.item.id, project_id)
            if ln.qty > outstanding:
                raise HTTPException(
                    409,
                    f"Cannot approve {req.code}: {ln.item_name} return quantity {ln.qty} exceeds the "
                    f"approved unreturned quantity ({outstanding})",
                )
            result = db.execute(update(Item).where(Item.id == ln.item.id)
                                .values(qty=Item.qty + ln.qty, updated_at=datetime.now()))
            after = before + ln.qty
        else:
            result = db.execute(update(Item).where(Item.id == ln.item.id, Item.qty >= ln.qty)
                                .values(qty=Item.qty - ln.qty, updated_at=datetime.now()))
            after = before - ln.qty
        if result.rowcount != 1:
            raise HTTPException(409, f"Insufficient stock: {ln.item_name} needs {ln.qty}, only {before} in stock")
        ln.item.qty = after
        movement = "stock_in" if is_return else "stock_out"
        sign = f"+{ln.qty}" if is_return else f"−{ln.qty}"
        audit(db, "inventory", movement,
              f"{ln.item.name} ({ln.part_number}) {sign} for {req.code} approved by {me.full_name}", me,
              f"Qty {before} → {after} · {'Returned' if is_return else 'Requested'} by {req.requester.full_name}")
        if not is_return and after <= ln.item.min_qty:
            notify_admins(db, "Low stock alert", f"{ln.item.name} ({ln.part_number}) is at {after} {ln.item.unit} "
                          f"(minimum {ln.item.min_qty}).", kind="stock", ref_type="item", ref_id=ln.item.id)

    req.status, req.decided_by_id, req.decided_at, req.decision_note = "approved", me.id, datetime.now(), data.note
    line_summary = ", ".join(f"{ln.item_name} × {ln.qty}" for ln in req.lines)
    if is_return:
        user_title, user_body = f"Return {req.code} accepted ✔", "Thank you — the returned items were added back to stock."
        admin_title, admin_body = f"Return {req.code} accepted", f"{me.full_name} accepted the return from {req.requester.full_name}."
        audit_action = "return_approved"
    else:
        user_title = f"Request {req.code} approved ✔"
        user_body = f"Approved by {me.full_name}. {line_summary}\nPlease collect your items from the store."
        admin_title = f"{req.code} approved"
        admin_body = f"{me.full_name} approved {req.code} requested by {req.requester.full_name}."
        audit_action = "approved"
    if data.note:
        user_body += f"\nNote: {data.note}"
    notify(db, [req.requester], user_title, user_body, kind="approved", ref_type="request", ref_id=req.id)
    notify_admins(db, admin_title, admin_body, kind="approved", ref_type="request", ref_id=req.id, exclude=me)
    audit(db, "request", audit_action, f"{me.full_name} approved {req.code} of {req.requester.full_name}", me, data.note)
    db.commit()
    return request_out(req, True)


@router.post("/{rid}/reject")
def reject(rid: int, data: DecisionIn, me: User = Depends(permission_user("approvals")), db: Session = Depends(get_db)):
    req = _request_or_404(db, rid)
    if req.status != "pending":
        raise HTTPException(409, f"Request already {req.status}")
    req.status, req.decided_by_id, req.decided_at, req.decision_note = "rejected", me.id, datetime.now(), data.note
    noun = "return" if req.kind == "return" else "request"
    notify(db, [req.requester], f"{noun.title()} {req.code} rejected ✘",
           f"Rejected by {me.full_name}." + (f"\nReason: {data.note}" if data.note else ""),
           kind="rejected", ref_type="request", ref_id=req.id)
    notify_admins(db, f"{req.code} rejected", f"{me.full_name} rejected {req.code} submitted by {req.requester.full_name}.",
                  kind="rejected", ref_type="request", ref_id=req.id, exclude=me)
    audit(db, "request", "rejected", f"{me.full_name} rejected {req.code} of {req.requester.full_name}", me, data.note)
    db.commit()
    return request_out(req, True)


@router.post("/{rid}/cancel")
def cancel(rid: int, me: User = Depends(current_user), db: Session = Depends(get_db)):
    req = _request_or_404(db, rid)
    if req.status != "pending":
        raise HTTPException(409, f"Request already {req.status}")
    if req.requester_id != me.id:
        raise HTTPException(403, "You can only cancel your own requests")
    req.status, req.decided_at, req.decided_by_id = "cancelled", datetime.now(), me.id
    audit(db, "request", "cancelled", f"{me.full_name} cancelled {req.code}", me)
    notify_admins(db, f"{req.code} cancelled", f"{me.full_name} cancelled {req.kind} {req.code}.", kind="request",
                  ref_type="request", ref_id=req.id)
    db.commit()
    return request_out(req, me.is_admin)
