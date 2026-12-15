"""First-run data: initial administrator and (optionally) a polished demo dataset."""
import random
import secrets
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .config import DATA_DIR, DEFAULT_ADMIN_EMAIL, DEFAULT_ADMIN_PASSWORD, SEED_DEMO
from .models import AuditLog, Category, Item, Notification, Project, RequestLine, StoreRequest, User
from .security import hash_secret, normalize_answer, verify_secret

CATS = [
    ("Electronics", "Boards, sensors, ICs and modules", "#714B67"),
    ("Mechanical", "Bearings, fasteners, motors", "#017E84"),
    ("Tools", "Hand and power tools", "#C4A052"),
    ("3D Printing", "Filaments, nozzles, resins", "#E46E78"),
    ("Networking", "Cables, switches, routers", "#5B7FD6"),
    ("Office", "Stationery and consumables", "#7C8B9A"),
]
ITEMS = [
    ("EL-ARD-UNO", "Arduino Uno R3", 42, 10, "Shelf A1", "Electronics", "Arduino SRL", 23.5),
    ("EL-RPI-5-8G", "Raspberry Pi 5 (8GB)", 18, 5, "Shelf A2", "Electronics", "Raspberry Pi Ltd", 80.0),
    ("EL-ESP32-WR", "ESP32-WROOM DevKit", 75, 15, "Shelf A1", "Electronics", "Espressif", 6.9),
    ("EL-SEN-DHT22", "DHT22 Temperature Sensor", 6, 10, "Drawer B3", "Electronics", "Aosong", 4.2),
    ("EL-LID-A1M8", "RPLidar A1M8", 4, 2, "Cabinet C1", "Electronics", "Slamtec", 99.0),
    ("ME-NEMA17", "NEMA 17 Stepper Motor", 30, 8, "Shelf D2", "Mechanical", "StepperOnline", 12.0),
    ("ME-BRG-608ZZ", "608ZZ Ball Bearing", 240, 50, "Drawer D5", "Mechanical", "SKF", 0.6),
    ("ME-M3-SET", "M3 Screw Assortment Kit", 12, 4, "Drawer D1", "Mechanical", "Bossard", 14.5),
    ("TL-SOLD-T12", "T12 Soldering Station", 7, 2, "Cabinet T1", "Tools", "Hakko", 65.0),
    ("TL-DMM-117", "Fluke 117 Multimeter", 5, 2, "Cabinet T1", "Tools", "Fluke", 210.0),
    ("TL-DRL-18V", "18V Cordless Drill", 3, 2, "Cabinet T2", "Tools", "Bosch", 145.0),
    ("3D-PLA-BLK", "PLA Filament 1.75mm Black 1kg", 26, 10, "Rack P1", "3D Printing", "Prusament", 24.0),
    ("3D-PETG-CLR", "PETG Filament 1.75mm Clear 1kg", 9, 10, "Rack P1", "3D Printing", "Prusament", 27.0),
    ("3D-NZL-04", "Hardened Nozzle 0.4mm", 20, 5, "Drawer P2", "3D Printing", "E3D", 18.0),
    ("NW-CAT6-305", "CAT6 Cable Box 305m", 4, 2, "Floor N1", "Networking", "Belden", 120.0),
    ("NW-SW-24P", "24-Port Gigabit Switch", 2, 1, "Cabinet N2", "Networking", "Cisco", 310.0),
    ("OF-A4-500", "A4 Paper Ream (500 sheets)", 60, 20, "Shelf O1", "Office", "Double A", 5.5),
    ("OF-MRK-SET", "Whiteboard Marker Set", 14, 6, "Shelf O2", "Office", "Pilot", 7.0),
]


def _initial_password() -> tuple[str, bool]:
    if DEFAULT_ADMIN_PASSWORD:
        return DEFAULT_ADMIN_PASSWORD, False
    password = secrets.token_urlsafe(12)
    path = DATA_DIR / "INITIAL_ADMIN_PASSWORD.txt"
    path.write_text(f"KII Central Store initial administrator\n\nUsername: {DEFAULT_ADMIN_EMAIL}\nPassword: {password}\n\n"
                    "Sign in, change this password immediately, then delete this file.\n")
    try:
        path.chmod(0o600)
    except OSError:
        pass
    return password, True


def seed(db: Session):
    if db.scalar(select(func.count()).select_from(User)):
        return
    password, generated = _initial_password()
    admin = User(username=DEFAULT_ADMIN_EMAIL, full_name="Store Administrator", role="admin",
                 password_hash=hash_secret(password), department="Central Store",
                 recovery_question="What is the name of the institute?",
                 recovery_answer_hash=hash_secret(normalize_answer("kii")),
                 must_change_password=generated)
    db.add(admin)
    db.flush()
    db.add(AuditLog(category="account", action="created", summary="System created administrator account",
                    actor_id=None))
    if not SEED_DEMO:
        db.commit()
        return

    rnd = random.Random(7)  # nosec B311
    admin2 = User(username="sara@kii.krd", full_name="Sara Ahmed", role="admin", department="Operations",
                  password_hash=hash_secret("Admin@123"), created_by_id=admin.id)
    users = [User(username=f"{u}@kii.krd", full_name=n, role="user", department=d,
                  password_hash=hash_secret("User@123"), created_by_id=admin.id,
                  recovery_question="Favourite colour?", recovery_answer_hash=hash_secret("blue"))
             for u, n, d in [("user", "Karwan Omar", "Robotics Lab"), ("lana", "Lana Jalal", "IoT Lab"),
                             ("hawre", "Hawre Aziz", "Fabrication Lab")]]
    db.add_all([admin2, *users])
    db.flush()
    for u in [admin2, *users]:
        db.add(AuditLog(category="account", action="created",
                        summary=f"{admin.full_name} created {u.role} account {u.full_name} ({u.username})",
                        actor_id=admin.id))

    cats = {}
    for name, desc, color in CATS:
        cats[name] = Category(name=name, description=desc, color=color)
        db.add(cats[name])
    db.flush()
    items = []
    for pn, name, qty, mn, loc, cat, sup, cost in ITEMS:
        it = Item(part_number=pn, name=name, qty=qty, min_qty=mn, location=loc, category_id=cats[cat].id,
                  supplier=sup, cost=cost, created_by_id=admin.id,
                  created_at=datetime.now() - timedelta(days=rnd.randint(15, 60)))
        db.add(it)
        items.append(it)
        db.add(AuditLog(category="inventory", action="item_added",
                        summary=f"{admin.full_name} added {name} ({pn}) qty {qty}", actor_id=admin.id,
                        created_at=it.created_at))
    db.flush()

    projects = [Project(code="PRJ-001", name="Autonomous Delivery Robot", manager="Karwan Omar", budget=5000),
                Project(code="PRJ-002", name="Smart Greenhouse IoT", manager="Lana Jalal", budget=2500),
                Project(code="PRJ-003", name="Makerspace Upgrade", manager="Hawre Aziz", budget=8000)]
    db.add_all(projects)
    db.flush()

    for n in range(16):
        u = rnd.choice(users)
        p = rnd.choice(projects)
        created = datetime.now() - timedelta(days=rnd.randint(0, 13), hours=rnd.randint(0, 8))
        status = "pending" if n < 4 else rnd.choice(["approved", "approved", "approved", "rejected"])
        r = StoreRequest(requester_id=u.id, approver_id=admin.id, project_id=p.id, status=status,
                         source=rnd.choice(["pc", "mobile"]), created_at=created)
        for it in rnd.sample(items, rnd.randint(1, 3)):
            qty = rnd.randint(1, min(4, max(1, it.qty)))
            r.lines.append(RequestLine(item_id=it.id, part_number=it.part_number, item_name=it.name,
                                       location=it.location, qty=qty, unit_cost=it.cost, project_id=p.id))
            if status == "approved":
                it.qty = max(0, it.qty - qty)
        if status != "pending":
            r.decided_by_id, r.decided_at = admin.id, created + timedelta(hours=2)
        db.add(r)
        db.flush()
        if status == "pending":
            db.add(Notification(user_id=admin.id, kind="request", title=f"New request {r.code} awaiting your approval",
                                body=f"{u.full_name} requested: " + ", ".join(f"{l.item_name} × {l.qty}" for l in r.lines),
                                ref_type="request", ref_id=r.id, created_at=created))
        db.add(AuditLog(category="request", action=status,
                        summary=f"{u.full_name} created {r.code}" if status == "pending"
                        else f"{admin.full_name} {status} {r.code} of {u.full_name}",
                        actor_id=admin.id if status != "pending" else u.id, created_at=r.decided_at or created))
    for u in users:
        db.add(Notification(user_id=u.id, kind="account", title="Welcome to KII Central Store",
                            body="Your account is ready. Scan an item with the mobile app or use Requests on PC."))
    db.commit()


def harden_known_default_passwords(db: Session) -> None:
    """Rotate legacy accounts still using the public demo passwords.

    Simply requiring a password change is not enough here: anyone on the network
    who knows the old public password could sign in first and choose the new one.
    Therefore first startup rotates those passwords to random local recovery
    passwords, writes them to a server-local file, and invalidates old tokens.
    """
    rotated: list[tuple[str, str]] = []
    for user in db.scalars(select(User)):
        if verify_secret("Admin@123", user.password_hash) or verify_secret("User@123", user.password_hash):
            temporary = secrets.token_urlsafe(12)
            user.password_hash = hash_secret(temporary)
            user.must_change_password = True
            user.token_version += 1
            rotated.append((user.username, temporary))
    if rotated:
        path = DATA_DIR / "LEGACY_ROTATED_PASSWORDS.txt"
        lines = ["KII Central Store legacy password rotation", "",
                 "These accounts used public demo passwords and were secured automatically.",
                 "Sign in with the temporary password, choose a new password immediately, then delete this file.", ""]
        lines += [f"{username}: {temporary}" for username, temporary in rotated]
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        try:
            path.chmod(0o600)
        except OSError:
            pass
        db.add(AuditLog(category="account", action="security_hardened",
                        summary=f"Rotated public demo passwords for {len(rotated)} legacy account(s)",
                        actor_id=None))
        db.commit()


def cleanup_temporary_credential_files(db: Session) -> None:
    """Remove first-run credential files once every account has chosen a password."""
    still_forced = db.scalar(select(func.count()).select_from(User).where(User.must_change_password.is_(True))) or 0
    if still_forced:
        return
    for name in ("INITIAL_ADMIN_PASSWORD.txt", "LEGACY_ROTATED_PASSWORDS.txt"):
        try:
            (DATA_DIR / name).unlink(missing_ok=True)
        except OSError:
            pass
