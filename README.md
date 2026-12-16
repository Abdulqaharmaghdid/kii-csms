# KII Central Store Management System

Kurdistan Innovation Institute central-store web application, written in Python with FastAPI and SQLAlchemy. SQLite is the simple default; PostgreSQL is supported as an advanced deployment option. PCs and phones use the same browser application and share accounts, inventory, approvals, notifications, reports and project stock. The user interface supports English, Kurdish Sorani and Arabic, including right-to-left layout.

## What users see

- The login page shows the KII logo and welcome screen.
- **Administrators** see the complete system: dashboard, inventory, categories, approvals, projects, history, accounts, notifications and settings.
- **Normal users** see a simplified mobile-first interface with three destinations:
  - **Request item**
  - **Return item**
  - **My status**

### Request item

A normal user can enter the part number by typing it, scanning it with the phone camera, or uploading/taking a photo of a QR/barcode. The project can also be typed, scanned or decoded from a photo. Each request line includes quantity and a 1–5 star item rating.

After adding an item to the request list, the form clears for the next item but keeps the same project selected, because several items often belong to one project. The user can change the project for later lines, review the list, then submit all lines together.

### Return item

The return form uses the same part-number, quantity and project workflow and additionally requires a return reason. Returns are approved by an administrator before stock is added back. The backend prevents returning more than the user has approved for that project.

## 1. Start on the main admin PC

1. Install Python 3.11 or newer (Python 3.12/3.13 recommended) from python.org. On Windows, tick **Add Python to PATH**.
2. Double-click **`Start KII Store (Windows).bat`**. Linux/macOS: run `./start_kii_store.sh`.
3. On first launch the system creates `data/INITIAL_ADMIN_PASSWORD.txt` containing a random administrator password.
4. Sign in as `admin@kii.krd` with that password. The system requires an immediate password change.
5. Delete `data/INITIAL_ADMIN_PASSWORD.txt` after the first successful sign-in.
6. Create real users in **Admin → Accounts**. Accounts created by an administrator must also change their password at first login.
7. Allow Python through the Windows Firewall for private networks when asked.

The console prints addresses similar to:

```text
This PC       : http://localhost:8000
Other devices : https://<pc-ip>:8443
Phones / HTTPS: https://<pc-ip>:8443
```

Use HTTPS for other computers and phones. Plain HTTP is bound to localhost by default; only expose it with `--http-host 0.0.0.0` on a small trusted LAN.

Options:

```bash
python run_server.py --port 9000 --https-port 9443
python run_server.py --http-host 0.0.0.0   # trusted LAN only
python run_server.py --no-http             # HTTPS only
python run_server.py --no-https            # local development only
```

### Upgrading an existing database that used demo passwords

Accounts still using the old public passwords `Admin@123` or `User@123` are not merely flagged, because an attacker could sign in and change them first. On startup the server rotates those passwords to random temporary passwords, invalidates old sessions, and writes the temporary credentials to `data/LEGACY_ROTATED_PASSWORDS.txt` on the server. Open that file locally, sign in, set a new password, and then delete the file.

## 2. Phones: Android and iPhone

1. Connect the phone to the same network as the server.
2. Open **Settings → Phone access** in the admin interface and scan the shown QR code, or manually open `https://<server-ip>:8443`.
3. The development certificate is self-signed, so the browser may warn the first time. Choose **Advanced → Proceed** only on your own trusted network.
4. Sign in. Optional: use the browser menu and choose **Add to Home screen**.

Camera scanning requires a secure `https://` page on real phones. If camera permission or HTTPS is unavailable, the forms still support photo upload decoding and manual typing.

### Android application

A lightweight native Android wrapper is available from **Settings → Mobile app → Download Android APK** in the cloud deployment. It opens the same Railway-hosted system in a full-screen app shell, supports camera scanning and uses the same accounts and permissions. Because it is distributed directly rather than through Google Play, Android may ask the user to allow installation from the browser.

The Android source is in `android/`. Release builds require the local signing configuration in `android/keystore.properties`; never commit the keystore or passwords.

### iPhone and iPad application

Apple does not allow Android-style direct APK installation. The supported immediate iPhone/iPad method is the installable web app:

1. Open the public KII Store link in **Safari**.
2. Sign in.
3. Open **Settings → Mobile app → Install iPhone app** and follow the illustrated steps, or tap **Share → Add to Home Screen** directly.
4. Open **KII Store** from the home screen.

The installed iPhone version uses the correct KII home-screen icon, runs full-screen without the Safari address bar, supports camera scanning and uses the same account/system. A native TestFlight/App Store IPA would additionally require an Apple Developer account and Apple signing infrastructure.

## 3. Languages and mobile usability

The interface can be switched between **English**, **کوردی (سۆرانی)** and **العربية** from the language selector on the sign-in screen or from **Settings → Language**. Kurdish and Arabic automatically use a right-to-left layout and an Arabic-script font. The preference is stored in the browser and in the user's backend profile, so notification text follows the account language where templates are available.

Normal users receive a simplified mobile-first interface. On phones it uses compact, readable app-like typography, comfortable touch targets, two large request/return actions, full-width forms, scan/photo controls, high-contrast status cards, haptic feedback, offline warnings, a first-login tutorial, install guidance, one-tap repeat requests and a clear success confirmation. Administrators retain the complete desktop-style control panel and can still use it responsively on a phone.

## 4. Administration workflow

1. A user submits a request or return.
2. Administrators receive a notification.
3. An administrator opens **Requests**, reviews the item list, project, rating or return reason, then approves/rejects it.
4. Approval is transactional:
   - item requests reduce stock only if enough stock exists;
   - returns increase stock;
   - double approval is prevented;
   - audit entries and notifications are written with the decision.
5. Approved quantities count toward project inventory. Project budgets and item costs are hidden from normal users.

## 5. Security measures included

- Bcrypt password hashing.
- Random first-run administrator password instead of a public default.
- Mandatory password change for generated/admin-created/legacy-demo credentials.
- Password changes invalidate old login tokens.
- Login, registration and forgot-password rate limiting.
- Server-side administrator authorization checks.
- Cost, supplier and project-budget redaction for normal users.
- Validation for roles, statuses, quantities, budgets, costs, ratings, input lengths and barcode-safe part numbers.
- Controlled foreign-key/integrity-error responses.
- Security headers and same-origin default networking.
- Disabled public API docs unless explicitly enabled.
- SQLite WAL mode, foreign keys and atomic approval transactions.
- Return quantities are revalidated immediately before approval so stock cannot be created by concurrent approvals.
- Case-insensitive uniqueness checks for usernames, categories, part numbers and project codes where the existing data permits database indexes.
- Export hardening for PDF markup, spreadsheet formulas and download filenames.
- Authentication audit events for sign-in success/failure and password changes.
- Optional TOTP two-factor authentication for administrator accounts, configured in **My Account**.
- Granular backend permissions for inventory, projects, approvals, account administration and history in addition to the administrator role. Delegated account managers cannot create/change administrators, grant permissions, promote themselves or reset administrator passwords.
- Monetary values are stored as integer cents internally while retaining decimal input/output at the API boundary.
- Request/photo upload size validation, multipart image verification and server-side image resizing.
- Structured rotating application logs in `data/logs/`.
- Automatic removal of temporary credential files after every forced password change is completed.

### Emergency local password reset

If every administrator is locked out, run this on the server computer:

```bash
python reset_password.py admin@kii.krd
```

The generated temporary password is printed once, is not written to disk, invalidates old sessions, and must be changed after sign-in. To remove the old legacy credential file after resetting the affected accounts, run the command with `--clear-legacy-file` for the final reset.

## 6. Data, backup and restore

Everything important is in `data/`:

- `kii_store.db` — database
- `secret.key` — token-signing secret
- `cert.pem` / `key.pem` — local HTTPS certificate
- `backups/` — encrypted automatic and manual SQLite database backups
- `backup_encryption.key` — encryption key for backups; store a copy separately and securely
- `item_photos/` — resized item photos
- `logs/` — rotating application logs

The server makes an encrypted database backup at startup and once every 24 hours while running. Administrators can also create a manual backup through the API endpoint `POST /api/backup`.

Manual encrypted backup and verification:

```bash
python backup_tool.py create
python backup_tool.py list
python backup_tool.py verify data/backups/<file>.db.enc
```

Copy only encrypted `.db.enc` backups offsite. Keep `backup_encryption.key` separately in a password manager/KMS or secure offline storage.

### Restore procedure

1. Stop the server.
2. Run `python backup_tool.py restore data/backups/<file>.db.enc` and type `RESTORE` when asked.
3. Start the server again.
4. Sign in and verify inventory, users and recent requests.

Test this procedure periodically. Protect backups because they contain user and inventory data.

## 7. Configuration

Environment variables:

| Variable | Default | Purpose |
|---|---|---|
| `KII_DATA_DIR` | `./data` | Database, key, certificate and backup location |
| `KII_DATABASE_URL` | SQLite in `KII_DATA_DIR` | Advanced database connection string |
| `KII_SECRET` | generated in `data/secret.key` | JWT signing secret |
| `KII_TOKEN_TTL_HOURS` | `12` | Login token lifetime |
| `KII_ADMIN_EMAIL` | `admin@kii.krd` | First administrator username |
| `KII_ADMIN_PASSWORD` | random generated | Only use for controlled automated provisioning |
| `KII_SEED_DEMO` | `0` | `1` creates demo inventory/users; not for production |
| `KII_ENABLE_DOCS` | `0` | `1` enables `/api/docs` for development |
| `KII_CORS_ORIGINS` | empty | Comma-separated origins if cross-origin API access is truly needed |
| `KII_SMTP_HOST` / `KII_SMTP_PORT` | empty / `587` | Optional email escalation |
| `KII_SMTP_USERNAME` / `KII_SMTP_PASSWORD` | empty | SMTP credentials |
| `KII_SMTP_FROM` | empty | Sender address for email escalation |
| `KII_TELEGRAM_TOKEN` / `KII_TELEGRAM_CHAT_ID` | empty | Optional Telegram escalation |

## 8. Internet deployment guidance

This is **not a static-only web app**. Firebase Hosting and ordinary GoDaddy shared hosting can host static files, but they cannot directly run this FastAPI backend and persistent SQLite database by themselves.

Recommended choices:

### Best simple production option: small VPS

Use a VPS from GoDaddy, Hetzner, DigitalOcean, Contabo, AWS Lightsail or similar. A small Ubuntu VPS is enough for a small team.

High-level setup:

1. Copy this project to the server.
2. Install Python 3.11 or newer (Python 3.12/3.13 recommended).
3. Run:

   ```bash
   python3 -m venv .venv
   .venv/bin/pip install -r requirements.txt
   ```

4. Run the application with `run_server.py` or `uvicorn server.main:app`.
5. Put it behind a reverse proxy such as Caddy or Nginx.
6. Use a real domain and Let's Encrypt certificate. This is important for camera scanning, browser trust, PWA installation and security.
7. Run it as a `systemd` service so it restarts after reboot.
8. Back up `data/` to a different machine or secure object storage.

Example `systemd` unit (`/etc/systemd/system/kii-store.service`):

```ini
[Unit]
Description=KII Central Store
After=network.target

[Service]
WorkingDirectory=/opt/kii-csms
Environment=PYTHONIOENCODING=utf-8
Environment=KII_DATA_DIR=/opt/kii-csms/data
ExecStart=/opt/kii-csms/.venv/bin/python /opt/kii-csms/run_server.py --port 8000 --no-https
Restart=always
RestartSec=5
User=kii

[Install]
WantedBy=multi-user.target
```

Example Caddy reverse proxy (`/etc/caddy/Caddyfile`):

```caddy
store.example.com {
    reverse_proxy 127.0.0.1:8000
}
```

Then enable the service and reload Caddy:

```bash
sudo systemctl enable --now kii-store
sudo systemctl reload caddy
```

For public internet use, prefer letting Caddy/Nginx terminate trusted HTTPS and expose only ports 80/443 publicly. Keep the application itself on localhost.

### Container platforms

Render, Railway, Fly.io or similar platforms can run it, but SQLite needs a persistent disk/volume. Without a persistent volume the database will be lost when the container restarts.

### Railway cloud test deployment

This repository includes a production `Dockerfile`, `docker-entrypoint.sh` and `railway.toml` for Railway. Railway runs the container independently of your laptop and provides a public HTTPS `*.up.railway.app` address.

Required Railway setup:

1. Connect or upload this repository as a Railway service.
2. Attach a persistent volume mounted at `/data`.
3. Set `KII_DATA_DIR=/data` if it is not already present.
4. Keep `KII_ENABLE_DOCS=0` unless API documentation is intentionally needed.
5. Deploy and open the generated Railway domain.
6. Retrieve the first administrator password securely from the deployed `/data/INITIAL_ADMIN_PASSWORD.txt`, sign in, change it immediately, and delete the file.
7. Create individual accounts for team members instead of sharing the administrator account.

Railway's free/test plans can sleep after inactivity and have monthly usage limits, so they are appropriate for team evaluation rather than final production. Use a paid always-on service or VPS for production.

### Larger multi-instance deployment

If many users or multiple server replicas are needed, migrate from SQLite to managed PostgreSQL. Install `requirements-postgres.txt`, set `KII_DATABASE_URL` to a `postgresql+psycopg://` connection string, and use PostgreSQL-native backup tooling. Test migration and restore before relying on it.

Detailed production files and a full deployment checklist are in `deploy/PRODUCTION.md`, `deploy/kii-store.service`, `deploy/Caddyfile.example` and `deploy/nginx.conf.example`.

## 9. Development and regression tests

Install test dependencies and run:

```bash
python -m pip install -r requirements-dev.txt
python -m pytest tests -q
python -m compileall -q server run_server.py reset_password.py backup_tool.py migrate_tool.py
node --check server/web/js/core.js
node --check server/web/js/pages.js
node --check server/web/js/mobile.js
node --check server/web/js/simple.js
node --check server/web/js/i18n.js
node --check server/web/js/app.js
```

The tests cover first-login password enforcement, validation, privacy redaction, request approval, no-project returns, concurrent return protection, malicious project identifiers, export-injection hardening, backup creation, security headers, legacy schema migration, integer-cent money handling, language preferences, TOTP, item photos, stock taking, printable inventory cards and delegated-privilege escalation prevention.

## 10. Branding

Replace these files with official artwork if needed:

- `assets/kiilogo.png` and `assets/kiiwp.png`
- `server/web/img/kiilogo.png` and `server/web/img/kiiwp.png`
- `server/web/img/icon-192.png` and `server/web/img/icon-512.png`

## 11. Project layout

```text
run_server.py          start HTTP + HTTPS servers and create the local certificate
server/main.py         FastAPI application, security middleware and static web hosting
server/routers/        auth, users, inventory, requests, projects, activity
server/migrations.py   lightweight legacy SQLite schema upgrades
server/services/       labels, exports, notifications/audit, escalation, localization, backup and TOTP helpers
server/web/            desktop/mobile frontend, service worker and manifest
tests/                 backend regression tests
deploy/                production service, reverse proxy, backup and deployment examples
migrations/            Alembic migration environment and baseline schema
data/                  database, keys, certificates and backups (created at runtime)
```


## 12. License and third-party notices

The application code is currently proprietary to Kurdistan Innovation Institute; see `LICENSE`. Vendored third-party browser assets and their licenses are documented in `licenses/NOTICE.md`.
