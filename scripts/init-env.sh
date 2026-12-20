#!/usr/bin/env bash
# Create .env with random local credentials. Existing values are kept.
set -euo pipefail
cd "$(dirname "$0")/.."
[ -f .env ] || cp .env.example .env
rand() { python3 -c 'import secrets; print(secrets.token_urlsafe(24))'; }
for key in POSTGRES_PASSWORD EVENTFLOW_APP_PASSWORD SEED_PASSWORD; do
  if grep -qE "^${key}=$" .env; then
    sed -i.bak "s|^${key}=$|${key}=$(rand)|" .env && rm -f .env.bak
  fi
done
chmod 600 .env
echo ".env ready (values not printed)"
