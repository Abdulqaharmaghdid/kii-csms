import re

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Category, Item, User
from ..schemas import CategoryIn, ItemIn, ItemUpdateIn
from ..security import admin_user, current_user
from ..serializers import category_out, item_out
from ..services.activity import audit, notify, notify_admins, regular_users, stamp
from ..services.exports import render
from ..services.labels import build_label

router = APIRouter(prefix="/api", tags=["inventory"])


# ---------------- Categories ----------------
@router.get("/categories")
def list_categories(_: User = Depends(current_user), db: Session = Depends(get_db)):
    stats = dict(((cid, (cnt, q)) for cid, cnt, q in db.execute(
        select(Item.category_id, func.count(Item.id), func.coalesce(func.sum(Item.qty), 0)).group_by(Item.category_id))))
    return [category_out(c, *stats.get(c.id, (0, 0))) for c in db.scalars(select(Category).order_by(Category.name))]


def _get_or_create_category(db: Session, name: str, me: User) -> Category:
    c = db.scalar(select(Category).where(func.lower(Category.name) == name.strip().lower()))
    if c:
        return c
    c = Category(name=name.strip())
    db.add(c)
    db.flush()
    audit(db, "inventory", "category_created", f"Category '{c.name}' created", me)
    return c


@router.post("/categories")
def create_category(data: CategoryIn, me: User = Depends(admin_user), db: Session = Depends(get_db)):
    if db.scalar(select(Category).where(func.lower(Category.name) == data.name.strip().lower())):
        raise HTTPException(409, "Category already exists")
    c = Category(name=data.name.strip(), description=data.description, color=data.color)
    db.add(c)
    db.flush()
    audit(db, "inventory", "category_created", f"{me.full_name} created category '{c.name}'", me)
    db.commit()
    return category_out(c)


@router.put("/categories/{cid}")
def update_category(cid: int, data: CategoryIn, me: User = Depends(admin_user), db: Session = Depends(get_db)):
    c = db.get(Category, cid)
    if not c:
        raise HTTPException(404, "Category not found")
    old = c.name
    c.name, c.description, c.color = data.name.strip(), data.description, data.color
    audit(db, "inventory", "category_updated", f"{me.full_name} updated category '{old}' → '{c.name}'", me)
    db.commit()
    return category_out(c)


@router.delete("/categories/{cid}")
def delete_category(cid: int, me: User = Depends(admin_user), db: Session = Depends(get_db)):
    c = db.get(Category, cid)
    if not c:
        raise HTTPException(404, "Category not found")
    for it in c.items:
        it.category_id = None
    audit(db, "inventory", "category_deleted", f"{me.full_name} deleted category '{c.name}'", me)
    db.delete(c)
    db.commit()
    return {"ok": True}


# ---------------- Items ----------------
def _query(db: Session, q: str = "", category_id: int | None = None, low: bool = False, limit: int = 1000):
    stmt = select(Item).outerjoin(Category)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Item.part_number.ilike(like), Item.name.ilike(like), Item.location.ilike(like),
                              Item.notes.ilike(like), Category.name.ilike(like)))
    if category_id:
        stmt = stmt.where(Item.category_id == category_id)
    if low:
        stmt = stmt.where(Item.qty <= Item.min_qty)
    return list(db.scalars(stmt.order_by(Item.name).limit(limit)))


@router.get("/items")
def list_items(q: str = "", category_id: int | None = None, low: bool = False,
               limit: int = Query(1000, ge=1, le=5000),
               me: User = Depends(current_user), db: Session = Depends(get_db)):
    return [item_out(i, me.is_admin) for i in _query(db, q, category_id, low, limit)]


@router.get("/items/export")
def export_items(fmt: str = Query("pdf", pattern="^(pdf|xlsx|csv)$"), q: str = "", category_id: int | None = None,
                 me: User = Depends(current_user), db: Session = Depends(get_db)):
    items = _query(db, q, category_id, limit=5000)
    headers = ["No.", "Part Number", "Name", "Qty", "Location", "Category", "Notes"]
    if me.is_admin:
        headers += ["Supplier", "Unit Cost", "Value"]
    rows = []
    for n, i in enumerate(items, 1):
        row = [n, i.part_number, i.name, f"{i.qty} {i.unit}", i.location, i.category.name if i.category else "",
               i.notes]
        if me.is_admin:
            row += [i.supplier, f"{i.cost:,.2f}", f"{i.cost * i.qty:,.2f}"]
        rows.append(row)
    totals = [f"Total items: {len(items)}", f"Total quantity: {sum(i.qty for i in items):,}"]
    if me.is_admin:
        totals.append(f"Total stock value: {sum(i.qty * i.cost for i in items):,.2f}")
    data, mime = render(fmt, "KII Inventory List", headers, rows, totals)
    return Response(data, media_type=mime,
                    headers={"Content-Disposition": f'attachment; filename="kii_inventory.{fmt}"'})


@router.get("/items/by-code/{code}")
def item_by_code(code: str, me: User = Depends(current_user), db: Session = Depends(get_db)):
    code = code.strip()
    if code.upper().startswith("KII:"):
        code = code[4:]
    it = db.scalar(select(Item).where(func.lower(Item.part_number) == code.lower()))
    if not it:
        raise HTTPException(404, f"No item found for code '{code}'")
    return item_out(it, me.is_admin)


@router.get("/items/{item_id}")
def get_item(item_id: int, me: User = Depends(current_user), db: Session = Depends(get_db)):
    it = db.get(Item, item_id)
    if not it:
        raise HTTPException(404, "Item not found")
    return item_out(it, me.is_admin)


@router.get("/items/{item_id}/label.png")
def item_label(item_id: int, _: User = Depends(current_user), db: Session = Depends(get_db)):
    it = db.get(Item, item_id)
    if not it:
        raise HTTPException(404, "Item not found")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/ -]{0,79}", it.part_number):
        raise HTTPException(400, "This legacy part number is not barcode-safe. Edit it to use letters, numbers, spaces, dots, dashes, underscores or slashes.")
    return Response(build_label(it.part_number, it.name, it.location), media_type="image/png")


@router.post("/items")
def create_item(data: ItemIn, me: User = Depends(admin_user), db: Session = Depends(get_db)):
    pn = data.part_number.strip()
    if db.scalar(select(Item).where(func.lower(Item.part_number) == pn.lower())):
        raise HTTPException(409, f"Part number {pn} already exists")
    if data.category_id and not db.get(Category, data.category_id):
        raise HTTPException(400, "Selected category does not exist")
    payload = data.model_dump(exclude={"category_name"})
    if data.category_name and not data.category_id:
        payload["category_id"] = _get_or_create_category(db, data.category_name, me).id
    payload["part_number"] = pn
    it = Item(**payload, created_by_id=me.id)
    db.add(it)
    db.flush()
    db.refresh(it)
    cat = it.category.name if it.category else "Uncategorised"
    audit(db, "inventory", "item_added",
          f"{me.full_name} added {it.name} ({it.part_number}) qty {it.qty}",
          me, f"Location: {it.location} · Category: {cat} · Supplier: {it.supplier} · Cost: {it.cost}")
    notify_admins(db, "New item added to inventory",
                  f"{it.name} · PN {it.part_number} · Qty {it.qty} {it.unit}\nCategory: {cat} · Location: {it.location}\n"
                  f"Supplier: {it.supplier or '-'} · Unit cost: {it.cost:,.2f}\nAdded by {me.full_name} on {stamp(it.created_at)}",
                  kind="inventory", ref_type="item", ref_id=it.id)
    notify(db, regular_users(db), "New item available",
           f"{it.name} · PN {it.part_number} · Qty {it.qty} {it.unit}", kind="inventory", ref_type="item", ref_id=it.id)
    db.commit()
    return item_out(it, True)


@router.put("/items/{item_id}")
def update_item(item_id: int, data: ItemUpdateIn, me: User = Depends(admin_user), db: Session = Depends(get_db)):
    it = db.get(Item, item_id)
    if not it:
        raise HTTPException(404, "Item not found")
    if data.category_id is not None and not db.get(Category, data.category_id):
        raise HTTPException(400, "Selected category does not exist")
    changes = []
    for k, v in data.model_dump(exclude_unset=True).items():
        if k == "part_number" and v and v.lower() != it.part_number.lower():
            if db.scalar(select(Item).where(func.lower(Item.part_number) == v.lower())):
                raise HTTPException(409, f"Part number {v} already exists")
        if getattr(it, k) != v:
            changes.append(f"{k}: {getattr(it, k)} → {v}")
            setattr(it, k, v)
    if changes:
        audit(db, "inventory", "item_edited", f"{me.full_name} edited {it.name} ({it.part_number})", me,
              "; ".join(changes))
        notify_admins(db, "Inventory item edited",
                      f"{me.full_name} edited {it.name} ({it.part_number}):\n" + "\n".join(changes),
                      kind="inventory", ref_type="item", ref_id=it.id, exclude=me)
    db.commit()
    db.refresh(it)
    return item_out(it, True)


@router.delete("/items/{item_id}")
def delete_item(item_id: int, me: User = Depends(admin_user), db: Session = Depends(get_db)):
    it = db.get(Item, item_id)
    if not it:
        raise HTTPException(404, "Item not found")
    audit(db, "inventory", "item_deleted", f"{me.full_name} deleted {it.name} ({it.part_number})", me,
          f"Qty at deletion: {it.qty}")
    notify_admins(db, "Inventory item deleted", f"{me.full_name} deleted {it.name} ({it.part_number}), qty {it.qty}.",
                  kind="inventory", exclude=me)
    db.delete(it)
    db.commit()
    return {"ok": True}
