import re
from io import BytesIO

from reportlab.lib.pagesizes import A6, landscape
from reportlab.pdfgen import canvas

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Project, RequestLine, StoreRequest, User
from ..schemas import ProjectIn
from ..security import admin_user, current_user, permission_user
from ..serializers import project_out
from ..services.activity import audit
from ..services.exports import render

router = APIRouter(prefix="/api/projects", tags=["projects"])


def _download_filename(code: str, fmt: str) -> str:
    safe = re.sub(r"[^A-Za-z0-9._-]+", "_", code).strip("._") or "project"
    return f'attachment; filename="project_{safe}.{fmt}"'


def _summary(db: Session, p: Project, admin: bool) -> dict:
    rows = db.execute(
        select(RequestLine.part_number, RequestLine.item_name, RequestLine.location, StoreRequest.status,
               StoreRequest.kind, func.sum(RequestLine.qty), func.sum(RequestLine.qty * RequestLine.unit_cost),
               func.max(RequestLine.unit_cost))
        .join(StoreRequest).where(func.coalesce(RequestLine.project_id, StoreRequest.project_id) == p.id)
        .group_by(RequestLine.part_number, RequestLine.item_name, RequestLine.location, StoreRequest.status, StoreRequest.kind)
    ).all()
    items: dict[str, dict] = {}
    for pn, name, loc, status, kind, qty, cost, unit in rows:
        d = items.setdefault(pn, {"part_number": pn, "name": name, "location": loc, "issued_qty": 0,
                                  "pending_qty": 0, "unit_cost": unit or 0, "total_cost": 0.0})
        if status == "approved":
            sign = -1 if kind == "return" else 1
            d["issued_qty"] += sign * qty
            d["total_cost"] += sign * (cost or 0)
        elif status == "pending" and kind == "request":
            d["pending_qty"] += qty
    lst = sorted(items.values(), key=lambda x: x["name"])
    counts = dict(db.execute(
        select(StoreRequest.status, func.count(func.distinct(StoreRequest.id)))
        .select_from(StoreRequest)
        .join(RequestLine, RequestLine.request_id == StoreRequest.id)
        .where(func.coalesce(RequestLine.project_id, StoreRequest.project_id) == p.id)
        .group_by(StoreRequest.status)
    ).all())
    out = project_out(p, admin)
    out.update({
        "items": lst, "item_lines": len(lst),
        "total_issued": sum(i["issued_qty"] for i in lst), "total_pending": sum(i["pending_qty"] for i in lst),
        "requests": sum(counts.values()), "approved_requests": counts.get("approved", 0),
        "pending_requests": counts.get("pending", 0), "rejected_requests": counts.get("rejected", 0),
    })
    total_cost = round(sum(i["total_cost"] for i in lst), 2)
    if admin:
        out["total_cost"] = total_cost
        out["budget_used_pct"] = round(total_cost / p.budget * 100, 1) if p.budget else None
    else:
        for i in lst:
            i.pop("unit_cost"), i.pop("total_cost")
    return out


@router.get("")
def list_projects(me: User = Depends(current_user), db: Session = Depends(get_db)):
    return [_summary(db, p, me.is_admin) for p in db.scalars(select(Project).order_by(Project.code))]


@router.get("/{pid}/cards.pdf")
def project_cards(pid: int, me: User = Depends(current_user), db: Session = Depends(get_db)):
    p = db.get(Project, pid)
    if not p:
        raise HTTPException(404, "Project not found")
    summary = _summary(db, p, me.is_admin)
    buf = BytesIO()
    w, h = landscape(A6)
    pdf = canvas.Canvas(buf, pagesize=(w, h))
    for item in summary["items"] or [dict(part_number="", name="No items issued yet", location="", issued_qty=0, pending_qty=0)]:
        pdf.setFillColorRGB(0.16, 0.10, 0.18)
        pdf.rect(0, 0, w, 18, fill=1, stroke=0)
        pdf.setFillColorRGB(1, 1, 1)
        pdf.setFont("Helvetica-Bold", 8)
        pdf.drawString(8, h - 13, f"KII PROJECT INVENTORY · {p.code}")
        pdf.setFillColorRGB(0.16, 0.10, 0.18)
        pdf.setFont("Helvetica-Bold", 12)
        pdf.drawString(8, h - 38, item["name"][:48])
        pdf.setFont("Helvetica", 8)
        pdf.drawString(8, h - 53, f"PN: {item['part_number'] or '-'}  ·  Shelf: {item['location'] or '-'}")
        pdf.drawString(8, h - 66, f"Issued: {item['issued_qty']}  ·  Pending: {item['pending_qty']}")
        pdf.setFont("Helvetica-Oblique", 7)
        pdf.drawRightString(w - 8, 8, f"Project: {p.name} · Manager: {p.manager or '-'}")
        pdf.showPage()
    pdf.save()
    safe = re.sub(r"[^A-Za-z0-9._-]+", "_", p.code).strip("._") or "project"
    return Response(buf.getvalue(), media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="project_{safe}_cards.pdf"'})


@router.get("/{pid}")
def get_project(pid: int, me: User = Depends(current_user), db: Session = Depends(get_db)):
    p = db.get(Project, pid)
    if not p:
        raise HTTPException(404, "Project not found")
    return _summary(db, p, me.is_admin)


@router.get("/{pid}/export")
def export_project(pid: int, fmt: str = Query("pdf", pattern="^(pdf|xlsx|csv)$"), me: User = Depends(current_user),
                   db: Session = Depends(get_db)):
    p = db.get(Project, pid)
    if not p:
        raise HTTPException(404, "Project not found")
    s = _summary(db, p, me.is_admin)
    headers = ["No.", "Part Number", "Item", "Location", "Issued Qty", "Pending Qty"]
    if me.is_admin:
        headers += ["Unit Cost", "Total Cost"]
    rows = []
    for n, i in enumerate(s["items"], 1):
        r = [n, i["part_number"], i["name"], i["location"], i["issued_qty"], i["pending_qty"]]
        if me.is_admin:
            r += [f"{i['unit_cost']:,.2f}", f"{i['total_cost']:,.2f}"]
        rows.append(r)
    totals = [f"Project: {p.code} · {p.name}", f"Total issued: {s['total_issued']}", f"Pending: {s['total_pending']}"]
    if me.is_admin:
        totals.append(f"Total cost: {s['total_cost']:,.2f}")
    data, mime = render(fmt, f"KII Project Inventory — {p.code}", headers, rows, totals)
    return Response(data, media_type=mime,
                    headers={"Content-Disposition": _download_filename(p.code, fmt)})


@router.post("")
def create_project(data: ProjectIn, me: User = Depends(permission_user("projects")), db: Session = Depends(get_db)):
    code = data.code.strip().upper()
    if db.scalar(select(Project).where(func.upper(Project.code) == code)):
        raise HTTPException(409, "Project ID already exists")
    p = Project(**{**data.model_dump(), "code": code})
    db.add(p)
    db.flush()
    audit(db, "inventory", "project_created", f"{me.full_name} created project {p.code} · {p.name}", me)
    db.commit()
    return project_out(p)


@router.put("/{pid}")
def update_project(pid: int, data: ProjectIn, me: User = Depends(permission_user("projects")), db: Session = Depends(get_db)):
    p = db.get(Project, pid)
    if not p:
        raise HTTPException(404, "Project not found")
    for k, v in data.model_dump().items():
        setattr(p, k, v.strip().upper() if k == "code" else v)
    audit(db, "inventory", "project_updated", f"{me.full_name} updated project {p.code}", me)
    db.commit()
    return project_out(p)


@router.delete("/{pid}")
def delete_project(pid: int, me: User = Depends(permission_user("projects")), db: Session = Depends(get_db)):
    p = db.get(Project, pid)
    if not p:
        raise HTTPException(404, "Project not found")
    has_requests = db.scalar(select(func.count()).select_from(StoreRequest).where(StoreRequest.project_id == pid))
    has_lines = db.scalar(select(func.count()).select_from(RequestLine).where(RequestLine.project_id == pid))
    if has_requests or has_lines:
        raise HTTPException(409, "Project has requests; set its status to 'closed' instead")
    audit(db, "inventory", "project_deleted", f"{me.full_name} deleted project {p.code}", me)
    db.delete(p)
    db.commit()
    return {"ok": True}
