#!/usr/bin/env bash
# Backup and restore check (Task 06, docs/RUNBOOK.md "Recover from a backup").
#
# 1. pg_dump of the live "eventflow" database (custom format) inside the db container.
# 2. Restore into an isolated database "eventflow_restore_check" in the same container.
# 3. Compare row counts of every table, the applied migrations and the fact sequence per event.
# 4. Drop the isolated database. The dump is kept in backups/ (ignored by Git) unless KEEP_DUMP=0.
#
# Nothing here touches the live database except reading it. Credentials stay inside the container.
set -euo pipefail
cd "$(dirname "$0")/.."

COMPOSE=${COMPOSE:-docker compose}
TARGET=eventflow_restore_check
STAMP=$(date -u +%Y%m%dT%H%M%SZ)
DUMP="backups/eventflow-${STAMP}.dump"
mkdir -p backups

psql_in() { # database, sql
  $COMPOSE exec -T db psql -v ON_ERROR_STOP=1 -U eventflow -d "$1" -At -c "$2"
}

counts() { # database -> "table count" lines, sorted
  local tables sql=""
  tables=$(psql_in "$1" "SELECT tablename FROM pg_tables WHERE schemaname = 'public' ORDER BY tablename")
  for t in $tables; do sql+="SELECT '${t}', count(*) FROM public.\"${t}\" UNION ALL "; done
  psql_in "$1" "${sql% UNION ALL } ORDER BY 1"
}

echo "backup-check: dumping eventflow to ${DUMP}"
$COMPOSE exec -T db pg_dump -U eventflow -d eventflow --format=custom --no-owner >"$DUMP"
test -s "$DUMP"

echo "backup-check: restoring into isolated database ${TARGET}"
psql_in postgres "DROP DATABASE IF EXISTS ${TARGET}" >/dev/null
psql_in postgres "CREATE DATABASE ${TARGET}" >/dev/null
trap 'psql_in postgres "DROP DATABASE IF EXISTS ${TARGET}" >/dev/null || true' EXIT
$COMPOSE exec -T db pg_restore -U eventflow -d "$TARGET" --no-owner --exit-on-error <"$DUMP"

live=$(counts eventflow)
restored=$(counts "$TARGET")
if [[ "$live" != "$restored" ]]; then
  echo "backup-check: FAILED row counts differ" >&2
  diff <(echo "$live") <(echo "$restored") >&2 || true
  exit 1
fi

q_migrations="SELECT string_agg(version || ':' || checksum, ',' ORDER BY version) FROM schema_migrations"
q_facts="SELECT coalesce(string_agg(event_id || ':' || n || ':' || last, ',' ORDER BY event_id), '-')
         FROM (SELECT event_id, count(*) AS n, max(seq) AS last FROM facts GROUP BY event_id) f"
for check in "$q_migrations" "$q_facts"; do
  if [[ "$(psql_in eventflow "$check")" != "$(psql_in "$TARGET" "$check")" ]]; then
    echo "backup-check: FAILED ${check%% FROM*}" >&2
    exit 1
  fi
done

tables=$(echo "$restored" | wc -l)
rows=$(echo "$restored" | awk -F'|' '{s += $2} END {print s}')
echo "backup-check: OK ${tables} tables, ${rows} rows, migrations and fact sequences identical"
[[ "${KEEP_DUMP:-1}" == "0" ]] && rm -f "$DUMP"
exit 0
