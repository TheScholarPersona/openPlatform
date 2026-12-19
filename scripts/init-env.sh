#!/usr/bin/env bash
# Creates the local .env file from .env.example and replaces every "change-me" with a random secret.
# An existing .env is never overwritten (it holds the secrets of the existing volumes).
set -euo pipefail
cd "$(dirname "$0")/.."

if [[ -f .env ]]; then
  echo ".env already exists, keeping it"
  exit 0
fi
command -v openssl >/dev/null || { echo "openssl is required" >&2; exit 1; }

umask 077
while IFS= read -r line || [[ -n "$line" ]]; do
  if [[ "$line" == *"=change-me" ]]; then
    echo "${line%=change-me}=$(openssl rand -hex 16)"
  else
    echo "$line"
  fi
done < .env.example > .env
echo "Created .env with random secrets (file mode 600)"
