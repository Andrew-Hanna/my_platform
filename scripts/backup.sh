#!/usr/bin/env bash
# Back up the LMS database to a custom-format dump file (H6.6).
# Usage: scripts/backup.sh [output_dir]
# Uses local pg_dump when DATABASE_URL is set and pg_dump is installed; otherwise runs pg_dump
# inside the Compose "db" container. Dumps older than KEEP_DAYS (default 14) are deleted.
set -euo pipefail
cd "$(dirname "$0")/.."

OUT="${1:-backups}"
KEEP_DAYS="${KEEP_DAYS:-14}"
mkdir -p "$OUT"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
FILE="$OUT/lms-$STAMP.dump"

if command -v pg_dump >/dev/null 2>&1 && [ -n "${DATABASE_URL:-}" ]; then
  # SQLAlchemy writes postgresql+psycopg://; pg_dump wants postgresql://
  URL="${DATABASE_URL/postgresql+psycopg:/postgresql:}"
  pg_dump --format=custom --no-owner --file "$FILE" "$URL"
else
  docker compose exec -T db pg_dump -U lms -d lms --format=custom --no-owner > "$FILE"
fi

if [ ! -s "$FILE" ]; then
  echo "backup failed: $FILE is empty" >&2
  rm -f "$FILE"
  exit 1
fi

find "$OUT" -name 'lms-*.dump' -mtime +"$KEEP_DAYS" -delete
echo "$FILE"
