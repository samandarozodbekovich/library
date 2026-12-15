#!/usr/bin/env bash
# Render "Start Command": bash scripts/render_start.sh
set -o errexit

# Doimiy disk ulangan bo'lsa (SQLITE_PATH=/var/data/db.sqlite3):
# birinchi ishga tushishda repodagi db.sqlite3 diskka nusxalanadi, keyin disk'dagisi ishlatiladi.
if [ -n "$SQLITE_PATH" ] && [ ! -f "$SQLITE_PATH" ]; then
  mkdir -p "$(dirname "$SQLITE_PATH")"
  cp db.sqlite3 "$SQLITE_PATH"
  echo "db.sqlite3 -> $SQLITE_PATH nusxalandi"
fi

python manage.py migrate --no-input
# SQLite bitta yozuvchini ko'taradi, shuning uchun bitta worker + bir nechta thread
exec gunicorn config.wsgi:application --bind "0.0.0.0:${PORT:-10000}" --workers 1 --threads 4 --timeout 60
