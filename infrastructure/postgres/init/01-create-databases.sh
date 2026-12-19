#!/usr/bin/env bash
# Creates the databases and roles of OpenPlatform and Camunda on the first start of the PostgreSQL container.
# Credentials are passed in as environment variables (see docker-compose.yml and .env).
set -euo pipefail

create_db() {
  local db="$1" user="$2" password="$3"
  psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname postgres \
       -v db="$db" -v usr="$user" -v pwd="$password" <<'SQL'
SELECT format('CREATE ROLE %I LOGIN PASSWORD %L', :'usr', :'pwd')
 WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = :'usr') \gexec
SELECT format('CREATE DATABASE %I OWNER %I', :'db', :'usr')
 WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = :'db') \gexec
SQL
}

create_db "$OPENPLATFORM_DB_NAME" "$OPENPLATFORM_DB_USERNAME" "$OPENPLATFORM_DB_PASSWORD"
create_db "$CAMUNDA_DB_NAME" "$CAMUNDA_DB_USERNAME" "$CAMUNDA_DB_PASSWORD"
echo "OpenPlatform and Camunda databases are ready"
