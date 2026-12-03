#!/usr/bin/env bash
# Render start command. Takes a pre-migration backup when migrations are pending, applies migrations,
# optionally starts the daily backup loop, then replaces this shell with gunicorn.
set -euo pipefail

if [ -n "${DATABASE_PATH:-}" ] && [ -f "$DATABASE_PATH" ]; then
  if ! python manage.py migrate --check >/dev/null 2>&1; then
    echo "Pending migrations detected; creating pre-migration backup."
    python manage.py backup_data --label pre-migrate
  fi
fi

python manage.py migrate --noinput
python manage.py collectstatic --noinput

case "${BACKUP_SCHEDULE_ENABLED:-0}" in
  1|true|yes|on)
    python manage.py run_backup_schedule &
    ;;
esac

exec gunicorn config.wsgi:application -c gunicorn.conf.py
