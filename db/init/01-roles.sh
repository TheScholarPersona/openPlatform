#!/bin/sh
# Runs once when the database volume is created. The owner role runs migrations; the application role
# gets data access only (no DDL), and cannot rewrite the append-only audit and fact logs.
set -eu
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
  -v app_password="$EVENTFLOW_APP_PASSWORD" <<'SQL'
CREATE ROLE eventflow_app LOGIN PASSWORD :'app_password';
GRANT CONNECT ON DATABASE eventflow TO eventflow_app;
GRANT USAGE ON SCHEMA public TO eventflow_app;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO eventflow_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT USAGE, SELECT ON SEQUENCES TO eventflow_app;
SQL
