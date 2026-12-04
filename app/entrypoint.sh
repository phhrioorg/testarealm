#!/bin/sh
set -e

# Safe to run on every start: Django takes a lock and skips what's applied.
python manage.py migrate --noinput

# /dev/shm for the worker heartbeat, because the root filesystem is read-only.
# No control socket: nothing uses it, and it can't be made on a read-only disk.
exec gunicorn testarealm.wsgi:application \
  --bind 0.0.0.0:8000 \
  --no-control-socket \
  --workers "${GUNICORN_WORKERS:-2}" \
  --worker-tmp-dir /dev/shm \
  --forwarded-allow-ips '*' \
  --access-logfile -
