#!/bin/sh
set -e

# Safe to run on every start: Django takes a lock and skips what's applied.
python manage.py migrate --noinput

# /dev/shm for the worker heartbeat, because the root filesystem is read-only.
exec gunicorn testarealm.wsgi:application \
  --bind 0.0.0.0:8000 \
  --workers "${GUNICORN_WORKERS:-2}" \
  --worker-tmp-dir /dev/shm \
  --forwarded-allow-ips '*' \
  --access-logfile -
