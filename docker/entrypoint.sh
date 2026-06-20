#!/bin/sh
set -eu

if [ "${DB_ENGINE:-sqlite}" = "mysql" ]; then
  echo "Waiting for MySQL at ${MYSQL_HOST:-mysql}:${MYSQL_PORT:-3306}..."
  until python - <<'PY'
import os
import pymysql

conn = pymysql.connect(
    host=os.environ.get("MYSQL_HOST", "mysql"),
    port=int(os.environ.get("MYSQL_PORT", "3306")),
    user=os.environ.get("MYSQL_USER", "root"),
    password=os.environ.get("MYSQL_PASSWORD", ""),
    database=os.environ.get("MYSQL_DATABASE", "movie_recommender_db"),
    connect_timeout=3,
)
conn.close()
PY
  do
    sleep 2
  done
fi

python manage.py migrate --noinput
python manage.py collectstatic --noinput

exec "$@"
