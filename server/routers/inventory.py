import csv
import logging
import re
from io import BytesIO, StringIO
from pathlib import Path

from PIL import Image, UnidentifiedImageError
from reportlab.lib.pagesizes import A6, landscape
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..config import DATA_DIR
from ..database import get_db
from ..models import Category, Item, RequestLine, StockCount, StoreRequest, User
from ..schemas import CategoryIn, ItemIn, ItemUpdateIn, StockCountIn
from ..security import admin_user, current_user, permission_user
from ..serializers import category_out, item_out
from ..services.activity import audit, notify, notify_admins, regular_users, stamp
from ..services.exports import render, to_xlsx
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
def create_category(data: CategoryIn, me: User = Depends(permission_user("inventory")), db: Session = Depends(get_db)):
    if db.scalar(select(Category).where(func.lower(Category.name) == data.name.strip().lower())):
        raise HTTPException(409, "Category already exists")
    c = Category(name=data.name.strip(), description=data.description, color=data.color)
    db.add(c)
    db.flush()
    audit(db, "inventory", "category_created", f"{me.full_name} created category '{c.name}'", me)
    db.commit()
    return category_out(c)


@router.put("/categories/{cid}")
def update_category(cid: int, data: CategoryIn, me: User = Depends(permission_user("inventory")), db: Session = Depends(get_db)):
    c = db.get(Category, cid)
    if not c:
        raise HTTPException(404, "Category not found")
    old = c.name
    c.name, c.description, c.color = data.name.strip(), data.description, data.color
    audit(db, "inventory", "category_updated", f"{me.full_name} updated category '{old}' → '{c.name}'", me)
    db.commit()
    return category_out(c)


@router.delete("/categories/{cid}")
def delete_category(cid: int, me: User = Depends(permission_user("inventory")), db: Session = Depends(get_db)):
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


@router.get("/frequent-items")
def frequent_items(me: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.execute(
        select(RequestLine.item_id, func.sum(RequestLine.qty).label("total_qty"), func.count(func.distinct(StoreRequest.id)).label("uses"))
        .join(StoreRequest, RequestLine.request_id == StoreRequest.id)
        .where(StoreRequest.requester_id == me.id, StoreRequest.kind == "request", StoreRequest.status == "approved")
        .group_by(RequestLine.item_id).order_by(func.count(func.distinct(StoreRequest.id)).desc(), func.sum(RequestLine.qty).desc()).limit(8)
    ).all()
    out = []
    for item_id, total_qty, uses in rows:
        it = db.get(Item, item_id)
        if it:
            d = item_out(it, me.is_admin)
            d.update({"uses": uses, "requested_total": total_qty})
            out.append(d)
    return out


@router.get("/item-locations")
def item_locations(_: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.execute(select(Item.location, func.count(Item.id), func.coalesce(func.sum(Item.qty), 0)).group_by(Item.location)).all()
    return [{"location": loc or "Unassigned", "items": count, "units": qty}
            for loc, count, qty in sorted(rows, key=lambda r: (r[0] or "").lower())]


@router.get("/inventory/cards.pdf")
def inventory_cards(_: User = Depends(current_user), db: Session = Depends(get_db)):
    items = list(db.scalars(select(Item).order_by(Item.location, Item.name).limit(500)))
    buf = BytesIO()
    w, h = landscape(A6)
    pdf = canvas.Canvas(buf, pagesize=(w, h))
    for it in items:
        pdf.setFillColorRGB(0.16, 0.10, 0.18)
        pdf.rect(0, 0, w, 18, fill=1, stroke=0)
        pdf.setFillColorRGB(1, 1, 1)
        pdf.setFont("Helvetica-Bold", 8)
        pdf.drawString(8, h - 13, "KII CENTRAL STORE")
        pdf.setFillColorRGB(0.16, 0.10, 0.18)
        pdf.setFont("Helvetica-Bold", 12)
        pdf.drawString(8, h - 38, (it.name or "")[:48])
        pdf.setFont("Helvetica", 8)
        pdf.drawString(8, h - 53, f"PN: {it.part_number}  ·  Location: {it.location or '-'}")
        pdf.drawString(8, h - 66, f"Unit: {it.unit}  ·  Minimum: {it.min_qty}")
        try:
            pdf.drawImage(ImageReader(BytesIO(build_label(it.part_number, "", ""))), w - 112, 8, width=100, height=58,
                          preserveAspectRatio=True, mask="auto")
        except Exception:
            logging.getLogger(__name__).debug("Could not render label on inventory card", exc_info=True)
        pdf.showPage()
    pdf.save()
    return Response(buf.getvalue(), media_type="application/pdf",
                    headers={"Content-Disposition": 'attachment; filename="inventory_cards.pdf"'})


@router.get("/items/{item_id}/photo")
def item_photo(item_id: int, _: User = Depends(current_user), db: Session = Depends(get_db)):
    it = db.get(Item, item_id)
    if not it or not it.photo_path:
        raise HTTPException(404, "Item photo not found")
    filename = Path(it.photo_path).name
    path = DATA_DIR / "item_photos" / filename
    if not path.exists():
        raise HTTPException(404, "Item photo file is missing")
    return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=3600"})


@router.post("/items/{item_id}/photo")
async def upload_item_photo(item_id: int, file: UploadFile = File(...), me: User = Depends(permission_user("inventory")),
                            db: Session = Depends(get_db)):
    it = db.get(Item, item_id)
    if not it:
        raise HTTPException(404, "Item not found")
    raw = await file.read(1_100_000)
    if len(raw) > 1_000_000:
        raise HTTPException(413, "Photo must be smaller than 1 MB")
    try:
        image = Image.open(BytesIO(raw))
        image.verify()
        image = Image.open(BytesIO(raw))
        if image.width * image.height > 20_000_000:
            raise HTTPException(413, "Photo dimensions are too large")
        image = image.convert("RGB")
    except HTTPException:
        raise
    except (UnidentifiedImageError, OSError):
        raise HTTPException(400, "Please upload a valid image file")
    image.thumbnail((900, 900))
    folder = DATA_DIR / "item_photos"
    folder.mkdir(parents=True, exist_ok=True)
    filename = f"item_{item_id}.jpg"
    target = folder / filename
    image.save(target, "JPEG", quality=86, optimize=True)
    it.photo_path = filename
    audit(db, "inventory", "item_photo", f"{me.full_name} updated the photo of {it.name} ({it.part_number})", me)
    db.commit()
    return {"ok": True, "photo_url": f"/api/items/{item_id}/photo"}


@router.post("/stock-counts")
def stock_counts(data: StockCountIn, me: User = Depends(permission_user("inventory")), db: Session = Depends(get_db)):
    results = []
    for line in data.lines:
        it = db.get(Item, line.item_id)
        if not it:
            raise HTTPException(404, f"Item {line.item_id} not found")
        diff = line.counted_qty - it.qty
        row = StockCount(item_id=it.id, system_qty=it.qty, counted_qty=line.counted_qty, difference=diff,
                         note=line.note, counted_by_id=me.id)
        db.add(row)
        if data.adjust and diff:
            before = it.qty
            it.qty = line.counted_qty
            audit(db, "inventory", "stock_adjusted", f"{it.name} ({it.part_number}) adjusted by stock count", me,
                  f"Qty {before} → {it.qty} · Difference {diff:+}")
        results.append({"item_id": it.id, "part_number": it.part_number, "name": it.name, "system_qty": row.system_qty,
                        "counted_qty": row.counted_qty, "difference": diff, "note": line.note})
    audit(db, "inventory", "stock_count", f"{me.full_name} completed a stock count of {len(results)} item(s)", me)
    db.commit()
    return {"ok": True, "adjusted": data.adjust, "results": results}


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
def create_item(data: ItemIn, me: User = Depends(permission_user("inventory")), db: Session = Depends(get_db)):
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
def update_item(item_id: int, data: ItemUpdateIn, me: User = Depends(permission_user("inventory")), db: Session = Depends(get_db)):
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
def delete_item(item_id: int, me: User = Depends(permission_user("inventory")), db: Session = Depends(get_db)):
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

# ---------------- Bulk import (Excel / CSV / Google Sheets export) ----------------
_IMPORT_HEADERS = {
    "part_number": {"partnumber", "partno", "pn", "code", "barcode", "part", "sku", "itemcode", "partid"},
    "name": {"name", "item", "itemname", "itemdescription", "description", "title", "material"},
    "category": {"category", "cat", "group", "type", "section", "categoryname"},
    "location": {"location", "loc", "shelf", "bin", "place", "store", "storage", "warehouse", "aisle"},
    "qty": {"qty", "quantity", "stock", "count", "amount", "onhand", "instock", "balance", "stockqty", "available"},
    "unit": {"unit", "uom", "units", "measure"},
    "min_qty": {"minqty", "min", "minimum", "minimumqty", "minquantity", "reorderlevel", "reorder"},
    "supplier": {"supplier", "vendor", "source", "brand", "suppliername"},
    "cost": {"cost", "price", "unitcost", "unitprice", "costprice", "buyprice", "purchaseprice"},
    "notes": {"notes", "note", "remarks", "comment", "comments", "remark"},
}
_PN_SAFE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/ -]{0,79}$")


def _import_rows(data: bytes, filename: str):
    """Yield (row_number, fields dict) for each data row in an xlsx or csv file."""
    rows: list[list[str]] = []
    if filename.lower().endswith((".xlsx", ".xlsm")) or data[:2] == b"PK":
        from openpyxl import load_workbook
        ws = load_workbook(BytesIO(data), read_only=True, data_only=True).active
        for row in ws.iter_rows(values_only=True):
            rows.append(["" if v is None else str(v).strip() for v in row])
    else:
        rows = [[c.strip() for c in r] for r in csv.reader(StringIO(data.decode("utf-8-sig", errors="replace")))]
    if not rows:
        raise HTTPException(400, "The file is empty")
    header = [re.sub(r"[^a-z0-9]+", "", str(h).lower()) for h in rows[0]]
    cols: dict[str, int] = {}
    for i, h in enumerate(header):
        for field, names in _IMPORT_HEADERS.items():
            if h in names and field not in cols:
                cols[field] = i
    if "part_number" not in cols or "name" not in cols:
        raise HTTPException(400, "The first row must contain 'part_number' and 'name' columns. "
                            "Download the Excel template for the correct format.")
    for n, row in enumerate(rows[1:], start=2):
        if any(row):
            yield n, {f: (row[i] if i < len(row) else "") for f, i in cols.items()}


def _import_int(value: str, field: str) -> int:
    if not value:
        return 0
    try:
        n = float(value.replace(",", ""))
    except ValueError:
        raise ValueError(f"{field} must be a number, got '{value}'")
    if n < 0:
        raise ValueError(f"{field} cannot be negative")
    return int(n)


def _import_cost(value: str) -> float:
    if not value:
        return 0.0
    try:
        n = float(value.replace("$", "").replace(",", "").strip())
    except ValueError:
        raise ValueError(f"cost must be a number, got '{value}'")
    if n < 0:
        raise ValueError("cost cannot be negative")
    return n


@router.get("/items/import/template")
def import_template(_: User = Depends(permission_user("inventory"))):
    headers = ["part_number", "name", "category", "location", "qty", "unit", "min_qty", "supplier", "cost", "notes"]
    example = [["EL-ARD-UNO", "Arduino Uno R3", "Electronics", "Shelf A-3", 10, "pcs", 2, "RoboShop Erbil", 24.5, "With USB cable"],
               ["CB-HDMI-2M", "HDMI cable 2m", "Cables", "Drawer B-1", 25, "pcs", 5, "", 3.75, ""]]
    return Response(to_xlsx("KII Store — item import template", headers, example),
                    media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": 'attachment; filename="kii_item_import_template.xlsx"'})


@router.post("/items/import")
def import_items(file: UploadFile = File(...), me: User = Depends(permission_user("inventory")), db: Session = Depends(get_db)):
    data = file.file.read()
    if len(data) > 5 * 1024 * 1024:
        raise HTTPException(400, "File is too large (max 5 MB)")
    rows = list(_import_rows(data, file.filename or ""))
    if len(rows) > 2000:
        raise HTTPException(400, "Too many rows (max 2000)")
    existing = {pn.lower() for (pn,) in db.execute(select(Item.part_number))}
    created, skipped, errors = 0, 0, []
    for n, r in rows:
        pn = (r.get("part_number") or "").strip()
        name = (r.get("name") or "").strip()
        try:
            if not pn:
                raise ValueError("part_number is empty")
            if not name:
                raise ValueError("name is empty")
            if not _PN_SAFE.match(pn):
                raise ValueError("part number must use letters, numbers, spaces, dots, dashes, underscores or slashes")
            if pn.lower() in existing:
                skipped += 1
                continue
            qty = _import_int(r.get("qty", ""), "qty")
            min_qty = _import_int(r.get("min_qty", ""), "min_qty")
            cost = _import_cost(r.get("cost", ""))
            if qty > 1_000_000 or min_qty > 1_000_000 or cost > 100_000_000:
                raise ValueError("value exceeds the allowed range")
            cat_name = (r.get("category") or "").strip()[:120]
            cat_id = _get_or_create_category(db, cat_name, me).id if cat_name else None
            it = Item(part_number=pn, name=name[:200], qty=qty, min_qty=min_qty,
                      unit=((r.get("unit") or "pcs").strip() or "pcs")[:20],
                      location=(r.get("location") or "")[:120], supplier=(r.get("supplier") or "")[:160],
                      notes=(r.get("notes") or "")[:5000], category_id=cat_id, created_by_id=me.id)
            it.cost = cost
            db.add(it)
            existing.add(pn.lower())
            created += 1
        except ValueError as exc:
            errors.append({"row": n, "detail": str(exc)})
    db.flush()
    audit(db, "inventory", "items_imported",
          f"{me.full_name} imported {created} items from {file.filename}", me,
          f"Created: {created} · duplicates skipped: {skipped} · row errors: {len(errors)}")
    if created:
        notify_admins(db, "Inventory import completed",
                      f"{me.full_name} imported {created} new items from {file.filename}. "
                      f"Skipped {skipped} duplicates; {len(errors)} rows had errors.",
                      kind="inventory", exclude=me)
    db.commit()
    return {"created": created, "skipped": skipped, "errors": errors[:50]}

