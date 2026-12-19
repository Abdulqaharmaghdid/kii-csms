import os
import re
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

os.environ["KII_DATA_DIR"] = tempfile.mkdtemp(prefix="kii-test-data-")
os.environ["KII_SEED_DEMO"] = "0"

from fastapi.testclient import TestClient  # noqa: E402

from server.main import app  # noqa: E402


def auth(token):
    return {"Authorization": f"Bearer {token}"}


def test_security_validation_and_request_return_workflow():
    client = TestClient(app)
    data_dir = Path(os.environ["KII_DATA_DIR"])
    first_password_text = (data_dir / "INITIAL_ADMIN_PASSWORD.txt").read_text(encoding="utf-8")
    first_password = re.search(r"Password: (\S+)", first_password_text).group(1)

    login = client.post("/api/auth/login", json={"username": "admin@kii.krd", "password": first_password})
    assert login.status_code == 200
    assert login.json()["user"]["must_change_password"] is True
    admin = auth(login.json()["token"])

    assert client.get("/api/items", headers=admin).status_code == 403
    changed = client.put(
        "/api/auth/me/password",
        headers=admin,
        json={"current_password": first_password, "new_password": "BetterPass1"},
    )
    assert changed.status_code == 200
    admin = auth(changed.json()["token"])

    category = client.post("/api/categories", headers=admin, json={"name": "Electronics", "description": "", "color": "#714B67"})
    assert category.status_code == 200

    bad_item = client.post(
        "/api/items",
        headers=admin,
        json={"part_number": "BAD-ئ", "name": "Invalid", "qty": 1, "min_qty": 0, "category_id": category.json()["id"]},
    )
    assert bad_item.status_code == 422

    negative_item = client.post(
        "/api/items",
        headers=admin,
        json={"part_number": "NEG-1", "name": "Invalid", "qty": 1, "min_qty": 0, "cost": -1, "category_id": category.json()["id"]},
    )
    assert negative_item.status_code == 422

    bad_category = client.post(
        "/api/items",
        headers=admin,
        json={"part_number": "FK-1", "name": "Invalid", "qty": 1, "min_qty": 0, "category_id": 99999},
    )
    assert bad_category.status_code == 400

    item = client.post(
        "/api/items",
        headers=admin,
        json={"part_number": "EL-TEST-1", "name": "Test item", "qty": 5, "min_qty": 1, "category_id": category.json()["id"]},
    )
    assert item.status_code == 200
    item_id = item.json()["id"]

    negative_project = client.post("/api/projects", headers=admin, json={"code": "NEG", "name": "Negative", "budget": -1})
    assert negative_project.status_code == 422
    project = client.post("/api/projects", headers=admin, json={"code": "PRJ-TEST", "name": "Test Project", "budget": 100})
    assert project.status_code == 200

    bad_user = client.post(
        "/api/users",
        headers=admin,
        json={"full_name": "Bad Role", "username": "bad@test.local", "password": "UserPass1", "role": "superuser"},
    )
    assert bad_user.status_code == 422
    weak_user = client.post(
        "/api/users",
        headers=admin,
        json={"full_name": "Weak Password", "username": "weak@test.local", "password": "password", "role": "user"},
    )
    assert weak_user.status_code == 422
    user = client.post(
        "/api/users",
        headers=admin,
        json={"full_name": "Normal User", "username": "user@test.local", "password": "UserPass1", "role": "user"},
    )
    assert user.status_code == 200

    user_login = client.post("/api/auth/login", json={"username": "user@test.local", "password": "UserPass1"})
    assert user_login.status_code == 200
    normal = auth(user_login.json()["token"])
    user_changed = client.put(
        "/api/auth/me/password",
        headers=normal,
        json={"current_password": "UserPass1", "new_password": "UserPass2"},
    )
    assert user_changed.status_code == 200
    normal = auth(user_changed.json()["token"])

    scanned_item = client.get("/api/items/by-code/EL-TEST-1", headers=normal)
    assert scanned_item.status_code == 200
    assert scanned_item.json()["part_number"] == "EL-TEST-1"
    assert "cost" not in scanned_item.json()
    prefixed_scan = client.get("/api/items/by-code/KII:EL-TEST-1", headers=normal)
    assert prefixed_scan.status_code == 200

    projects_for_user = client.get("/api/projects", headers=normal)
    assert projects_for_user.status_code == 200
    assert "budget" not in projects_for_user.json()[0]

    bad_rating = client.post(
        "/api/requests",
        headers=normal,
        json={"kind": "request", "lines": [{"item_id": item_id, "qty": 1, "project_code": "PRJ-TEST", "rating": 6}]},
    )
    assert bad_rating.status_code == 422

    request_response = client.post(
        "/api/requests",
        headers=normal,
        json={"kind": "request", "lines": [{"item_id": item_id, "qty": 2, "project_code": "PRJ-TEST", "rating": 4}]},
    )
    assert request_response.status_code == 200
    assert request_response.json()["kind"] == "request"
    assert request_response.json()["lines"][0]["rating"] == 4
    approve = client.post(f"/api/requests/{request_response.json()['id']}/approve", headers=admin, json={"note": ""})
    assert approve.status_code == 200
    assert client.get(f"/api/items/{item_id}", headers=admin).json()["qty"] == 3
    project_summary = client.get("/api/projects", headers=admin).json()[0]
    assert project_summary["total_issued"] == 2

    missing_reason = client.post(
        "/api/requests",
        headers=normal,
        json={"kind": "return", "lines": [{"item_id": item_id, "qty": 1, "project_code": "PRJ-TEST"}]},
    )
    assert missing_reason.status_code == 400
    return_response = client.post(
        "/api/requests",
        headers=normal,
        json={"kind": "return", "note": "not needed", "lines": [{"item_id": item_id, "qty": 1, "project_code": "PRJ-TEST"}]},
    )
    assert return_response.status_code == 200
    assert return_response.json()["kind"] == "return"
    approve_return = client.post(f"/api/requests/{return_response.json()['id']}/approve", headers=admin, json={"note": ""})
    assert approve_return.status_code == 200
    assert client.get(f"/api/items/{item_id}", headers=admin).json()["qty"] == 4
    project_summary = client.get("/api/projects", headers=admin).json()[0]
    assert project_summary["total_issued"] == 1

    excessive_return = client.post(
        "/api/requests",
        headers=normal,
        json={"kind": "return", "note": "test", "lines": [{"item_id": item_id, "qty": 2, "project_code": "PRJ-TEST"}]},
    )
    assert excessive_return.status_code == 400

    second_request = client.post(
        "/api/requests",
        headers=normal,
        json={"kind": "request", "lines": [{"item_id": item_id, "qty": 1, "project_code": "PRJ-TEST", "rating": 5}]},
    )
    assert second_request.status_code == 200
    second_id = second_request.json()["id"]

    def approve_concurrently(_):
        threaded_client = TestClient(app)
        return threaded_client.post(f"/api/requests/{second_id}/approve", headers=admin, json={"note": ""}).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = list(pool.map(approve_concurrently, range(2)))
    assert sorted(statuses) == [200, 409]
    assert client.get(f"/api/items/{item_id}", headers=admin).json()["qty"] == 3

    assert client.post("/api/backup", headers=admin).status_code == 200

    # Bulk item import: accepts the template format, skips duplicates, reports bad rows.
    from openpyxl import Workbook
    wb = Workbook(); ws = wb.active
    ws.append(["part_number", "name", "category", "location", "qty", "unit", "min_qty", "supplier", "cost", "notes"])
    ws.append(["IMP-1", "Imported one", "Imported", "A-1", 5, "pcs", 1, "", 2.5, ""])
    ws.append(["IMP-2", "Imported two", "Imported", "A-2", 3, "pcs", 0, "", 0, ""])
    ws.append(["EL-TEST-1", "Duplicate part", "X", "", 1, "pcs", 0, "", 0, ""])
    ws.append(["BAD!@#", "Invalid part number", "X", "", 1, "pcs", 0, "", 0, ""])
    buf = __import__("io").BytesIO(); wb.save(buf)
    imp = client.post("/api/items/import", headers=admin, files={"file": ("items.xlsx", buf.getvalue())})
    assert imp.status_code == 200, imp.text
    assert imp.json()["created"] == 2 and imp.json()["skipped"] == 1 and len(imp.json()["errors"]) == 1
    assert client.get("/api/items/import/template", headers=admin).status_code == 200
    assert client.get("/api/items/by-code/IMP-1", headers=normal).status_code == 200
    response = client.get("/api/health")
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"


def _admin_headers(client):
    login = client.post("/api/auth/login", json={"username": "admin@kii.krd", "password": "BetterPass1"})
    if login.status_code == 200:
        return auth(login.json()["token"])
    data_dir = Path(os.environ["KII_DATA_DIR"])
    first_password_text = (data_dir / "INITIAL_ADMIN_PASSWORD.txt").read_text(encoding="utf-8")
    first_password = re.search(r"Password: (\S+)", first_password_text).group(1)
    login = client.post("/api/auth/login", json={"username": "admin@kii.krd", "password": first_password})
    assert login.status_code == 200
    changed = client.put(
        "/api/auth/me/password",
        headers=auth(login.json()["token"]),
        json={"current_password": first_password, "new_password": "BetterPass1"},
    )
    assert changed.status_code == 200
    return auth(changed.json()["token"])


def test_no_project_returns_and_concurrent_return_invariants():
    import uuid

    client = TestClient(app)
    admin = _admin_headers(client)
    stamp = uuid.uuid4().hex[:8].upper()

    category = client.post("/api/categories", headers=admin, json={"name": f"Regression {stamp}", "description": "", "color": "#714B67"})
    assert category.status_code == 200
    item = client.post(
        "/api/items",
        headers=admin,
        json={"part_number": f"RG-{stamp}", "name": "Regression item", "qty": 6, "min_qty": 0, "category_id": category.json()["id"]},
    )
    assert item.status_code == 200
    item_id = item.json()["id"]

    # Project identifiers are deliberately restricted so they cannot corrupt headers,
    # downloads, reports or operating-system filenames.
    bad_project = client.post("/api/projects", headers=admin, json={"code": "BAD\r\nINJECT", "name": "Bad"})
    assert bad_project.status_code == 422

    username = f"user-{stamp.lower()}@test.local"
    user = client.post(
        "/api/users",
        headers=admin,
        json={"full_name": "Regression User", "username": username, "password": "UserPass1", "role": "user"},
    )
    assert user.status_code == 200
    login = client.post("/api/auth/login", json={"username": username, "password": "UserPass1"})
    assert login.status_code == 200
    normal = auth(login.json()["token"])
    changed = client.put("/api/auth/me/password", headers=normal, json={"current_password": "UserPass1", "new_password": "UserPass2"})
    assert changed.status_code == 200
    normal = auth(changed.json()["token"])

    # A no-project request uses the NULL-project bucket consistently and can be returned.
    req = client.post(
        "/api/requests",
        headers=normal,
        json={"kind": "request", "lines": [{"item_id": item_id, "qty": 5, "project_code": None, "rating": 4}]},
    )
    assert req.status_code == 200, req.text
    approved = client.post(f"/api/requests/{req.json()['id']}/approve", headers=admin, json={"note": ""})
    assert approved.status_code == 200, approved.text
    assert client.get(f"/api/items/{item_id}", headers=admin).json()["qty"] == 1

    ret = client.post(
        "/api/requests",
        headers=normal,
        json={"kind": "return", "note": "finished", "lines": [{"item_id": item_id, "qty": 1, "project_code": None}]},
    )
    assert ret.status_code == 200, ret.text
    approved_ret = client.post(f"/api/requests/{ret.json()['id']}/approve", headers=admin, json={"note": ""})
    assert approved_ret.status_code == 200, approved_ret.text
    assert client.get(f"/api/items/{item_id}", headers=admin).json()["qty"] == 2

    # Four units remain outstanding.  Eight simultaneous two-unit return attempts may
    # reserve at most four units; approval must never create stock or make the user's
    # outstanding balance negative.
    def create_return(_):
        threaded_client = TestClient(app)
        return threaded_client.post(
            "/api/requests",
            headers=normal,
            json={"kind": "return", "note": "concurrent regression", "lines": [{"item_id": item_id, "qty": 2, "project_code": None}]},
        )

    with ThreadPoolExecutor(max_workers=8) as pool:
        responses = list(pool.map(create_return, range(8)))
    accepted = [r.json()["id"] for r in responses if r.status_code == 200]
    assert len(accepted) == 2, [r.status_code for r in responses]

    def approve_return(rid):
        threaded_client = TestClient(app)
        return threaded_client.post(f"/api/requests/{rid}/approve", headers=admin, json={"note": ""}).status_code

    with ThreadPoolExecutor(max_workers=len(accepted)) as pool:
        approval_statuses = list(pool.map(approve_return, accepted))
    assert approval_statuses == [200] * len(accepted)
    assert client.get(f"/api/items/{item_id}", headers=admin).json()["qty"] == 6

    excessive = client.post(
        "/api/requests",
        headers=normal,
        json={"kind": "return", "note": "too much", "lines": [{"item_id": item_id, "qty": 2, "project_code": None}]},
    )
    assert excessive.status_code == 400



def test_delegated_accounts_permission_cannot_escalate_privileges():
    import uuid

    from server.main import _RATE_BUCKETS
    _RATE_BUCKETS.clear()

    client = TestClient(app)
    admin = _admin_headers(client)
    stamp = uuid.uuid4().hex[:8].lower()
    username = f"accounts-{stamp}@test.local"
    created = client.post(
        "/api/users",
        headers=admin,
        json={"full_name": "Delegated Accounts", "username": username, "password": "UserPass1", "role": "user",
              "permissions": ["accounts"]},
    )
    assert created.status_code == 200, created.text
    delegated_id = created.json()["id"]

    login = client.post("/api/auth/login", json={"username": username, "password": "UserPass1"})
    assert login.status_code == 200, login.text
    changed = client.put(
        "/api/auth/me/password",
        headers=auth(login.json()["token"]),
        json={"current_password": "UserPass1", "new_password": "UserPass2"},
    )
    assert changed.status_code == 200, changed.text
    delegated = auth(changed.json()["token"])

    assert client.get("/api/users", headers=delegated).status_code == 200
    normal_create = client.post(
        "/api/users",
        headers=delegated,
        json={"full_name": "Plain User", "username": f"plain-{stamp}@test.local", "password": "UserPass1", "role": "user"},
    )
    assert normal_create.status_code == 200, normal_create.text

    admin_create = client.post(
        "/api/users",
        headers=delegated,
        json={"full_name": "Escalation Attempt", "username": f"badadmin-{stamp}@test.local", "password": "UserPass1",
              "role": "admin"},
    )
    assert admin_create.status_code == 403
    permission_create = client.post(
        "/api/users",
        headers=delegated,
        json={"full_name": "Permission Attempt", "username": f"badperm-{stamp}@test.local", "password": "UserPass1",
              "role": "user", "permissions": ["inventory"]},
    )
    assert permission_create.status_code == 403

    self_promote = client.put(f"/api/users/{delegated_id}", headers=delegated, json={"role": "admin"})
    assert self_promote.status_code == 403
    users = client.get("/api/users", headers=admin).json()
    real_admin = next(u for u in users if u["username"] == "admin@kii.krd")
    edit_admin = client.put(f"/api/users/{real_admin['id']}", headers=delegated, json={"is_active": False})
    assert edit_admin.status_code == 403

    forgot = client.post("/api/auth/forgot", json={
        "username": "admin@kii.krd", "recovery_question": "", "recovery_answer": "",
        "admin_id": real_admin["id"], "note": "permission regression",
    })
    assert forgot.status_code == 200, forgot.text
    resets = client.get("/api/password-resets", headers=delegated).json()
    reset = next(r for r in resets if r["username"] == "admin@kii.krd" and r["status"] == "open")
    resolve = client.post(f"/api/password-resets/{reset['id']}/resolve", headers=delegated,
                          json={"new_password": "TakenOver1"})
    assert resolve.status_code == 403


def test_export_injection_hardening():
    from openpyxl import load_workbook

    from server.services.exports import render, to_pdf

    malicious_rows = [[1, "=2+2", "<b>not markup</b>", "+SUM(A1:A2)", "@cmd", "-10"]]
    csv_data, csv_mime = render("csv", "Export", ["No", "A", "B", "C", "D", "E"], malicious_rows)
    assert csv_mime == "text/csv"
    csv_text = csv_data.decode("utf-8-sig")
    assert "'=2+2" in csv_text
    assert "'+SUM(A1:A2)" in csv_text
    assert "'@cmd" in csv_text
    # Numeric-looking negative text is neutralized when it is supplied as text.
    assert "'-10" in csv_text

    xlsx_data, xlsx_mime = render("xlsx", "Export", ["No", "A", "B", "C", "D", "E"], malicious_rows)
    assert xlsx_mime.endswith("spreadsheetml.sheet")
    from io import BytesIO
    wb = load_workbook(BytesIO(xlsx_data))
    ws = wb.active
    values = [cell.value for row in ws.iter_rows() for cell in row if cell.value is not None]
    assert "'=2+2" in values
    assert "'+SUM(A1:A2)" in values

    # Markup-like and malformed HTML input must be treated as text, not interpreted
    # by ReportLab.  The important regression property is that PDF generation succeeds.
    pdf = to_pdf("Export <script>", ["A"], [["<b>bold</b>"], ["<unclosed"]], ["<b>total</b>"])
    assert pdf.startswith(b"%PDF")


def test_phase2_security_language_photos_stocktake_and_money():
    """Exercise the phase-2 professional features against the test application."""
    from io import BytesIO

    from PIL import Image

    from server.services.totp import totp_code

    client = TestClient(app)
    login = client.post("/api/auth/login", json={"username": "admin@kii.krd", "password": "BetterPass1"})
    assert login.status_code == 200, login.text
    admin = auth(login.json()["token"])

    # Money is accepted as decimal input but exposed at exact cent precision.
    item = client.post("/api/items", headers=admin, json={
        "part_number": "CENT-TEST-1", "name": "Cent precision", "qty": 3, "cost": 12.34,
    })
    assert item.status_code == 200, item.text
    item_id = item.json()["id"]
    assert item.json()["cost"] == 12.34

    # Per-user language preference is persisted through the profile endpoint.
    updated = client.put("/api/auth/me", headers=admin, json={"language": "ckb"})
    assert updated.status_code == 200
    assert updated.json()["language"] == "ckb"

    # TOTP setup/enablement requires a valid current authenticator code.
    setup = client.post("/api/auth/me/2fa/setup", headers=admin)
    assert setup.status_code == 200, setup.text
    secret = setup.json()["secret"]
    bad_enable = client.post("/api/auth/me/2fa/enable", headers=admin, json={"code": "000000"})
    assert bad_enable.status_code == 400
    enabled = client.post("/api/auth/me/2fa/enable", headers=admin, json={"code": totp_code(secret)})
    assert enabled.status_code == 200, enabled.text
    admin = auth(enabled.json()["token"])
    no_otp = client.post("/api/auth/login", json={"username": "admin@kii.krd", "password": "BetterPass1"})
    assert no_otp.status_code == 401
    with_otp = client.post("/api/auth/login", json={"username": "admin@kii.krd", "password": "BetterPass1", "otp": totp_code(secret)})
    assert with_otp.status_code == 200
    # Disable it again so repeated test runs do not depend on time-dependent state.
    disabled = client.post("/api/auth/me/2fa/disable", headers=admin,
                           json={"password": "BetterPass1", "code": totp_code(secret)})
    assert disabled.status_code == 200, disabled.text
    admin = auth(disabled.json()["token"])

    # Item photos are validated, resized and exposed through the authenticated photo endpoint.
    image = Image.new("RGB", (40, 40), (120, 30, 80))
    buf = BytesIO()
    image.save(buf, "PNG")
    photo = client.post(f"/api/items/{item_id}/photo", headers=admin,
                        files={"file": ("item.png", buf.getvalue(), "image/png")})
    assert photo.status_code == 200, photo.text
    fetched = client.get(f"/api/items/{item_id}/photo", headers=admin)
    assert fetched.status_code == 200
    assert fetched.content[:8] == b"\xff\xd8\xff\xe0\x00\x10JF" or fetched.content[:2] == b"\xff\xd8"

    # Frequent items, location map, printable cards and stock-taking APIs are available.
    assert client.get("/api/frequent-items", headers=admin).status_code == 200
    locations = client.get("/api/item-locations", headers=admin)
    assert locations.status_code == 200
    cards = client.get("/api/inventory/cards.pdf", headers=admin)
    assert cards.status_code == 200
    assert cards.content.startswith(b"%PDF")
    count = client.post("/api/stock-counts", headers=admin,
                        json={"adjust": True, "lines": [{"item_id": item_id, "counted_qty": 2, "note": "test count"}]})
    assert count.status_code == 200, count.text
    assert count.json()["results"][0]["difference"] == -1
    assert client.get(f"/api/items/{item_id}", headers=admin).json()["qty"] == 2


def test_normal_user_scanner_route_is_enabled_in_frontend():
    """Regression: normal users must be able to open the scan route, not only staff."""
    root = Path(__file__).resolve().parents[1]
    app_js = (root / "server/web/js/app.js").read_text(encoding="utf-8")
    simple_js = (root / "server/web/js/simple.js").read_text(encoding="utf-8")
    assert '"dashboard", "scan", "request", "return", "status"' in app_js
    assert 'href="#/scan" data-r="scan" class="fab"' in app_js
    assert '["nav.actions", "scan", "nav.scan", "qrcode-scan"]' in app_js
    assert 'scan: { title: t("nav.scan")' in simple_js
    assert 'async function simpleScan' in simple_js


def test_mobile_install_and_compact_layout_are_enabled_in_frontend():
    """Regression: settings expose the Android installer and mobile keeps compact app-like sizing."""
    root = Path(__file__).resolve().parents[1]
    pages_js = (root / "server/web/js/pages.js").read_text(encoding="utf-8")
    app_js = (root / "server/web/js/app.js").read_text(encoding="utf-8")
    index_html = (root / "server/web/index.html").read_text(encoding="utf-8")
    css = (root / "server/web/css/app.css").read_text(encoding="utf-8")
    assert "releases/latest/download/kii-store.apk" in pages_js
    assert 't("settings.mobileApp")' in pages_js
    assert 't("settings.downloadApk")' in pages_js
    assert 't("settings.installIosApp")' in pages_js
    assert "showIOSInstallInstructions" in app_js
    assert "settings.iosStep1" in app_js
    assert "apple-mobile-web-app-title" in index_html
    assert "img/apple-touch-icon.png" in index_html
    assert "body { font-size: 14.5px; }" in css
    assert ".m-nav { height: calc(64px" in css
    assert ".simple-action { min-height: 96px" in css

def test_desktop_admin_command_center_is_enabled_in_frontend():
    """Regression: desktop admin gets the command-center dashboard and responsive data tables."""
    root = Path(__file__).resolve().parents[1]
    pages_js = (root / "server/web/js/pages.js").read_text(encoding="utf-8")
    css = (root / "server/web/css/app.css").read_text(encoding="utf-8")
    sw = (root / "server/web/sw.js").read_text(encoding="utf-8")
    assert "dash-hero" in pages_js
    assert 't("dash.operations")' in pages_js
    assert ".dash-hero" in css
    assert "grid-template-columns: 278px 1fr" in css
    assert "table.t { width: max-content; min-width: 100%;" in css
    assert "rows.some(r => r.notes)" in pages_js
    assert "innerWidth > 1500" in pages_js
    assert "const inlineDetail = !mobile && innerWidth > 1500" in pages_js
    assert "kii-store-v11" in sw
    assert "caches.match(e.request).then" in sw
    assert 'class="nav-text"' in (root / "server/web/js/app.js").read_text(encoding="utf-8")

