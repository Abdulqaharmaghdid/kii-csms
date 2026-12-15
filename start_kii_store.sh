#!/usr/bin/env bash
# Linux / macOS launcher for the KII Central Store web server.
set -e
cd "$(dirname "$0")"
export PYTHONIOENCODING=utf-8

PYTHON_BIN=""
for candidate in python3.13 python3.12 python3.11; do
  if command -v "$candidate" >/dev/null 2>&1; then PYTHON_BIN="$candidate"; break; fi
done
if [ -z "$PYTHON_BIN" ]; then
  echo "Python 3.11 or newer is required. Please install Python 3.12 or 3.13." >&2
  exit 1
fi

if [ -x .venv/bin/python ] && ! .venv/bin/python -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)' >/dev/null 2>&1; then
  echo "The existing .venv uses Python older than 3.11. Delete or rename .venv, then run this script again." >&2
  exit 1
fi
if [ ! -x .venv/bin/python ]; then
  "$PYTHON_BIN" -m venv .venv
fi
if ! .venv/bin/python -c 'import fastapi, uvicorn, sqlalchemy' >/dev/null 2>&1; then
  .venv/bin/python -m pip install --upgrade pip
  .venv/bin/python -m pip install -r requirements.txt
fi
( sleep 3; if command -v xdg-open >/dev/null 2>&1; then xdg-open http://localhost:8000; elif command -v open >/dev/null 2>&1; then open http://localhost:8000; fi ) >/dev/null 2>&1 &
exec .venv/bin/python run_server.py "$@"
