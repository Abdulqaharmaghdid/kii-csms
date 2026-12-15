from .models import Category, Item, Notification, PasswordReset, Project, StoreRequest, User
from .services.activity import stamp


def user_out(u: User) -> dict:
    return {
        "id": u.id, "username": u.username, "full_name": u.full_name, "role": u.role,
        "department": u.department, "phone": u.phone, "is_active": u.is_active,
        "must_change_password": u.must_change_password, "recovery_question": u.recovery_question,
        "created_at": stamp(u.created_at), "last_login": stamp(u.last_login),
        "created_by": u.created_by.full_name if u.created_by else "System",
        "language": u.language, "totp_enabled": u.totp_enabled,
        "permissions": sorted(u.permission_set()),
    }


def category_out(c: Category, count: int = 0, qty: int = 0) -> dict:
    return {"id": c.id, "name": c.name, "description": c.description, "color": c.color,
            "item_count": count, "total_qty": qty}


def item_out(i: Item, admin: bool) -> dict:
    d = {
        "id": i.id, "part_number": i.part_number, "name": i.name, "qty": i.qty, "min_qty": i.min_qty,
        "unit": i.unit, "location": i.location, "notes": i.notes,
        "category_id": i.category_id, "category": i.category.name if i.category else "",
        "low_stock": i.qty <= i.min_qty, "updated_at": stamp(i.updated_at),
        "photo_url": f"/api/items/{i.id}/photo" if i.photo_path else "",
    }
    if admin:
        d.update({"cost": i.cost, "supplier": i.supplier, "value": round(i.cost * i.qty, 2),
                  "created_by": i.created_by.full_name if i.created_by else "",
                  "created_at": stamp(i.created_at)})
    return d


def project_out(p: Project, admin: bool = True) -> dict:
    d = {"id": p.id, "code": p.code, "name": p.name, "description": p.description,
         "manager": p.manager, "status": p.status, "created_at": stamp(p.created_at)}
    if admin:
        d["budget"] = p.budget
    return d


def request_out(r: StoreRequest, admin: bool) -> dict:
    lines = []
    total = 0.0
    for ln in r.lines:
        line_project = ln.project or r.project
        row = {"item_id": ln.item_id, "part_number": ln.part_number, "name": ln.item_name,
               "location": ln.location, "qty": ln.qty, "rating": ln.rating,
               "project_code": line_project.code if line_project else "",
               "project": f"{line_project.code} · {line_project.name}" if line_project else "",
               "available": ln.item.qty if ln.item else 0}
        if admin:
            row["unit_cost"] = ln.unit_cost
            row["total"] = round(ln.unit_cost * ln.qty, 2)
        total += ln.unit_cost * ln.qty
        lines.append(row)
    d = {
        "id": r.id, "code": r.code, "kind": r.kind, "status": r.status, "note": r.note, "source": r.source,
        "requester": r.requester.full_name, "requester_username": r.requester.username,
        "approver": r.approver.full_name if r.approver else "Any administrator",
        "project": f"{r.project.code} · {r.project.name}" if r.project else "",
        "project_code": r.project.code if r.project else "",
        "decided_by": r.decided_by.full_name if r.decided_by else "",
        "decision_note": r.decision_note, "created_at": stamp(r.created_at), "decided_at": stamp(r.decided_at),
        "lines": lines, "total_qty": sum(ln.qty for ln in r.lines),
        "summary": ", ".join(f"{ln.item_name} × {ln.qty}" for ln in r.lines),
    }
    if admin:
        d["total_cost"] = round(total, 2)
    return d


def notification_out(n: Notification) -> dict:
    return {"id": n.id, "kind": n.kind, "title": n.title, "body": n.body, "ref_type": n.ref_type,
            "ref_id": n.ref_id, "is_read": n.is_read, "created_at": stamp(n.created_at)}


def reset_out(p: PasswordReset) -> dict:
    return {"id": p.id, "username": p.username, "full_name": p.user.full_name if p.user else "Unknown account",
            "question": p.question, "answer_matches": p.answer_matches, "note": p.note, "status": p.status,
            "account_exists": p.user is not None, "created_at": stamp(p.created_at),
            "resolved_at": stamp(p.resolved_at)}
