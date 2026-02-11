#!/usr/bin/env sh
set -e

if [ "${WAIT_FOR_DB:-1}" = "1" ]; then
python - <<'PY'
import os
import time
import psycopg2

db_name = os.getenv("DB_NAME", "datathon")
db_user = os.getenv("DB_USER", "datathon")
db_password = os.getenv("DB_PASSWORD", "datathon")
db_host = os.getenv("DB_HOST", "db")
db_port = int(os.getenv("DB_PORT", "5432"))

for attempt in range(30):
    try:
        conn = psycopg2.connect(
            dbname=db_name,
            user=db_user,
            password=db_password,
            host=db_host,
            port=db_port,
        )
        conn.close()
        break
    except Exception:
        time.sleep(2)
else:
    raise SystemExit("Database not ready after 60 seconds.")
PY
fi

python manage.py migrate --noinput
python manage.py collectstatic --noinput
mkdir -p media/team_notebooks media/team_zips

exec gunicorn config.wsgi:application \
  --bind 0.0.0.0:8000 \
  --workers "${GUNICORN_WORKERS:-3}" \
  --timeout "${GUNICORN_TIMEOUT:-120}"
