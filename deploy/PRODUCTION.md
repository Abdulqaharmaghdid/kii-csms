# KII Central Store — production deployment checklist

This project can run as a professional single-server deployment.  The example files in this directory are starting points; adjust usernames, paths and domains for your organization.

## 1. Prepare the server

```bash
sudo useradd --system --home /opt/kii-csms --shell /usr/sbin/nologin kii || true
sudo mkdir -p /opt/kii-csms
sudo chown kii:kii /opt/kii-csms
# copy the repository to /opt/kii-csms, then:
cd /opt/kii-csms
python3.13 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

Protect `data/`.  It contains the database, token key, backup encryption key, photos and certificates:

```bash
chmod 700 /opt/kii-csms/data
```

## 2. Application service

Copy `deploy/kii-store.service` to `/etc/systemd/system/kii-store.service`, then:

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now kii-store
sudo systemctl status kii-store
journalctl -u kii-store -f
```

The application writes rotating logs to `data/logs/kii-store.log` (five files × 2 MiB) in addition to the systemd journal.

## 3. Trusted HTTPS

Use a real certificate.  Caddy is the simplest option:

1. Point `store.example.com` to the server.
2. Copy/edit `deploy/Caddyfile.example` into `/etc/caddy/Caddyfile`.
3. Run `sudo systemctl reload caddy`.

An Nginx example is also provided in `deploy/nginx.conf.example`.  Do not train users to bypass certificate warnings in production; self-signed certificates are only for initial LAN setup.

## 4. Database migrations

Alembic infrastructure is included.  New empty databases:

```bash
.venv/bin/python migrate_tool.py upgrade
```

Existing databases created before Alembic:

```bash
.venv/bin/python migrate_tool.py stamp-existing
```

Generate future migrations after changing `server/models.py`:

```bash
.venv/bin/alembic revision --autogenerate -m "describe_the_change"
# review the generated file carefully, then:
.venv/bin/python migrate_tool.py upgrade
```

Always create and verify a backup before upgrading the schema.

## 5. Encrypted backups and restore testing

Manual backup:

```bash
.venv/bin/python backup_tool.py create
.venv/bin/python backup_tool.py list
.venv/bin/python backup_tool.py verify data/backups/<file>.db.enc
```

Copy only `data/backups/*.db.enc` offsite.  Store `data/backup_encryption.key` separately in a password manager, KMS or secure offline location.  Without that key the encrypted backups cannot be restored.

`deploy/offsite-backup-example.sh` shows an rsync-based routine.  Schedule it with cron or systemd timers after adjusting the destination.

Restore drill:

1. Restore into a test machine or temporary `KII_DATA_DIR` first.
2. Stop the application.
3. Run `backup_tool.py restore <encrypted-file>` and type `RESTORE`.
4. Start the application and verify users, inventory and recent requests.

## 6. Optional PostgreSQL

SQLite is appropriate for one application process and a small/medium team.  For PostgreSQL:

```bash
.venv/bin/pip install -r requirements-postgres.txt
export KII_DATABASE_URL='postgresql+psycopg://kii:strong-password@db-host:5432/kii_store'
```

Create the database/user first, run Alembic migrations, then start the application.  Use PostgreSQL-native backups (`pg_dump`/`pg_basebackup`) rather than the SQLite backup tool.  Test the complete migration and restore path before production use.  Run one application instance unless you implement external locking/queueing.

## 7. Optional notification escalation

Password-reset and low-stock notifications can also be sent by email or Telegram when these environment variables are configured:

```bash
KII_SMTP_HOST=smtp.example.com
KII_SMTP_PORT=587
KII_SMTP_USERNAME=store@example.com
KII_SMTP_PASSWORD=...
KII_SMTP_FROM=store@example.com
KII_TELEGRAM_TOKEN=...
KII_TELEGRAM_CHAT_ID=...
```

Put them in a systemd `EnvironmentFile` with `0600` permissions rather than committing them.

## 8. Security hardening checklist

- Require administrators to enable TOTP in **My Account → Two-factor authentication**.
- Complete legacy password rotation and delete `data/LEGACY_ROTATED_PASSWORDS.txt`.
- Do not expose plain HTTP publicly.
- Keep API docs disabled unless needed (`KII_ENABLE_DOCS=0`).
- Run CI on every commit.
- Keep dependencies pinned and review updates monthly.
- Test a backup restore at least quarterly.
