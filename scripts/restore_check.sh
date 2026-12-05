#!/usr/bin/env bash
# Restore a backup into a new, empty database and check that key tables are readable (H6.6).
# Usage: scripts/restore_check.sh <dump file>
# Uses the Compose "db" container. The scratch database is dropped at the end.
set -euo pipefail
cd "$(dirname "$0")/.."

DUMP="${1:?usage: scripts/restore_check.sh <dump file>}"
DB="lms_restore_check"

docker compose exec -T db psql -U lms -d postgres -v ON_ERROR_STOP=1 \
  -c "DROP DATABASE IF EXISTS $DB" -c "CREATE DATABASE $DB"

cleanup() {
  docker compose exec -T db psql -U lms -d postgres -c "DROP DATABASE IF EXISTS $DB" >/dev/null || true
}
trap cleanup EXIT

docker compose exec -T db pg_restore -U lms -d "$DB" --no-owner --exit-on-error < "$DUMP"

for table in users courses enrollments lesson_progress audit_log; do
  count="$(docker compose exec -T db psql -U lms -d "$DB" -tAc "SELECT count(*) FROM $table")"
  echo "$table: $count rows"
done
echo "restore check passed: $DUMP"
