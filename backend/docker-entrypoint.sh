#!/bin/sh
# Runs on every container start: prepares the database, then starts the web server.
set -e

python manage.py migrate --noinput
python manage.py createcachetable   # shared rate-limit counters; harmless if Redis is used or the table exists
python manage.py seed_templates

# --timeout must exceed AI_TIMEOUT_SECONDS (60 by default) or slow AI calls are killed mid-request.
exec gunicorn config.wsgi:application \
    --bind "0.0.0.0:${PORT:-8000}" \
    --workers "${WEB_CONCURRENCY:-3}" \
    --timeout 120 \
    --access-logfile -