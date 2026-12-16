#!/bin/sh
set -eu

export KII_DATA_DIR="${KII_DATA_DIR:-/data}"
mkdir -p "$KII_DATA_DIR"

# Railway mounts persistent volumes as root.  Fix ownership once at startup,
# then run the application as the unprivileged kii user.
if [ "$(id -u)" = "0" ]; then
    chown -R kii:kii "$KII_DATA_DIR" 2>/dev/null || true
    exec gosu kii python run_server.py --http-host 0.0.0.0 --port "${PORT:-8000}" --no-https
fi

exec python run_server.py --http-host 0.0.0.0 --port "${PORT:-8000}" --no-https
