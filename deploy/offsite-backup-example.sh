#!/usr/bin/env bash
# Example encrypted offsite backup. Adjust paths and destination before use.
set -euo pipefail
cd /opt/kii-csms
.venv/bin/python backup_tool.py create
# Copy only encrypted backups; never copy backup_encryption.key to the same destination.
rsync -a --delete /opt/kii-csms/data/backups/ backup-user@backup-server:/backups/kii-store/
# Store /opt/kii-csms/data/backup_encryption.key separately in your password manager or KMS.
