#!/usr/bin/env bash
# OpenPlatform smoke test: builds the project, starts the complete local infrastructure with Docker Compose and checks
# the acceptance criteria of version 0.1 end to end, including a restart without data loss.
#
# Usage: ./scripts/smoke-test.sh [--skip-build] [--keep-running] [--reset]
#   --skip-build    do not run the Maven build (uses the existing jar)
#   --keep-running  leave the containers running after the test
#   --reset         remove existing containers and volumes before the test (all local data is lost)
#
# Every check is reported as PASS, FAIL or SKIP (not executable because of missing infrastructure).
# A Markdown report is written to smoke-results/. Exit code: 0 if no check failed.
set -uo pipefail
cd "$(dirname "$0")/.."

SKIP_BUILD=false; KEEP_RUNNING=false; RESET=false
for arg in "$@"; do
  case "$arg" in
    --skip-build) SKIP_BUILD=true ;;
    --keep-running) KEEP_RUNNING=true ;;
    --reset) RESET=true ;;
    *) echo "Unknown option: $arg" >&2; exit 2 ;;
  esac
done

TIMESTAMP=$(date -u +%Y%m%dT%H%M%SZ)
mkdir -p smoke-results
REPORT="smoke-results/smoke-test-${TIMESTAMP}.md"
PASSED=0; FAILED=0; SKIPPED=0
RESULTS=()

record() { # status, check, detail
  local status="$1" check="$2" detail="${3:-}"
  case "$status" in
    PASS) PASSED=$((PASSED + 1)); printf '\e[32m[PASS]\e[0m %s %s\n' "$check" "$detail" ;;
    FAIL) FAILED=$((FAILED + 1)); printf '\e[31m[FAIL]\e[0m %s %s\n' "$check" "$detail" ;;
    SKIP) SKIPPED=$((SKIPPED + 1)); printf '\e[33m[SKIP]\e[0m %s %s\n' "$check" "$detail" ;;
  esac
  RESULTS+=("| ${status} | ${check} | ${detail//|/\\|} |")
}

write_report() {
  {
    echo "# OpenPlatform Smoke-Test ${TIMESTAMP}"
    echo
    echo "- Git-Commit: $(git rev-parse --short HEAD 2>/dev/null || echo unbekannt)"
    echo "- Docker: $(docker --version 2>/dev/null || echo 'nicht verfügbar')"
    echo "- Ergebnis: ${PASSED} bestanden, ${FAILED} fehlgeschlagen, ${SKIPPED} nicht ausführbar"
    echo
    echo "| Status | Prüfung | Details |"
    echo "|---|---|---|"
    printf '%s\n' "${RESULTS[@]}"
  } > "$REPORT"
  echo
  echo "Report: $REPORT"
  echo "Summary: ${PASSED} passed, ${FAILED} failed, ${SKIPPED} skipped"
}

finish() {
  if [[ "$KEEP_RUNNING" == false ]] && command -v docker >/dev/null && docker info >/dev/null 2>&1; then
    docker compose stop >/dev/null 2>&1 || true
  fi
  write_report
  [[ $FAILED -eq 0 ]]
  exit $?
}

skip_rest() { # reason, checks...
  local reason="$1"; shift
  for c in "$@"; do record SKIP "$c" "$reason"; done
  finish
}

ALL_RUNTIME_CHECKS=("PostgreSQL erreichbar" "Camunda läuft" "BPMN/DMN bereitgestellt" "Anwendung gesund"
  "Auftrag anlegen" "Prozess gestartet" "Worker ausgeführt / Ergebnis" "Ergebnis persistent" "Idempotenz"
  "Neustart ohne Datenverlust")

# --- Prerequisites ---------------------------------------------------------------------------------------------------
for tool in curl jq; do
  command -v "$tool" >/dev/null || { record FAIL "Voraussetzung $tool" "nicht installiert"; finish; }
done
if ! command -v docker >/dev/null || ! docker info >/dev/null 2>&1; then
  record SKIP "Docker verfügbar" "Docker-Daemon nicht erreichbar"
  skip_rest "keine Docker-Infrastruktur" "${ALL_RUNTIME_CHECKS[@]}"
fi
record PASS "Docker verfügbar" "$(docker --version)"

./scripts/init-env.sh >/dev/null
set -a; source .env; set +a
APP="http://localhost:${OPENPLATFORM_HTTP_PORT:-8080}"
CAMUNDA="http://localhost:${CAMUNDA_HTTP_HOST_PORT:-8088}"

# --- Build -----------------------------------------------------------------------------------------------------------
if [[ "$SKIP_BUILD" == false ]]; then
  if ./mvnw -B -q -DskipTests package >"smoke-results/build-${TIMESTAMP}.log" 2>&1; then
    record PASS "Build mit Maven Wrapper" "./mvnw -DskipTests package"
  else
    record FAIL "Build mit Maven Wrapper" "siehe smoke-results/build-${TIMESTAMP}.log"
    skip_rest "Build fehlgeschlagen" "${ALL_RUNTIME_CHECKS[@]}"
  fi
else
  record SKIP "Build mit Maven Wrapper" "--skip-build"
fi

# --- Start infrastructure --------------------------------------------------------------------------------------------
if [[ "$RESET" == true ]]; then
  docker compose down -v --remove-orphans >/dev/null 2>&1
fi
if docker compose up -d --build --wait --wait-timeout 300 >"smoke-results/compose-${TIMESTAMP}.log" 2>&1; then
  record PASS "Infrastruktur gestartet" "docker compose up --wait"
else
  record FAIL "Infrastruktur gestartet" "siehe smoke-results/compose-${TIMESTAMP}.log"
  docker compose logs --no-color >>"smoke-results/compose-${TIMESTAMP}.log" 2>&1
  skip_rest "Infrastruktur nicht gestartet" "${ALL_RUNTIME_CHECKS[@]}"
fi

psql_app() {
  docker compose exec -T -e PGPASSWORD="$OPENPLATFORM_DB_PASSWORD" postgres \
    psql -h localhost -U "$OPENPLATFORM_DB_USERNAME" -d "$OPENPLATFORM_DB_NAME" -tAc "$1"
}

# --- Infrastructure checks -------------------------------------------------------------------------------------------
if [[ "$(psql_app 'SELECT 1' 2>/dev/null)" == "1" ]] && \
   docker compose exec -T -e PGPASSWORD="$CAMUNDA_DB_PASSWORD" postgres \
     psql -h localhost -U "$CAMUNDA_DB_USERNAME" -d "$CAMUNDA_DB_NAME" -tAc 'SELECT 1' >/dev/null 2>&1; then
  record PASS "PostgreSQL erreichbar" "Datenbanken ${OPENPLATFORM_DB_NAME} und ${CAMUNDA_DB_NAME}"
else
  record FAIL "PostgreSQL erreichbar"
fi

TOPOLOGY=$(curl -sf "$CAMUNDA/v2/topology")
if [[ -n "$TOPOLOGY" ]] && jq -e '.brokers | length > 0' <<<"$TOPOLOGY" >/dev/null; then
  record PASS "Camunda läuft" "Version $(jq -r '.gatewayVersion' <<<"$TOPOLOGY"), $(jq -r '.brokers | length' <<<"$TOPOLOGY") Broker"
else
  record FAIL "Camunda läuft" "GET /v2/topology fehlgeschlagen"
fi

wait_for() { # seconds, command...
  local timeout=$1; shift
  local end=$((SECONDS + timeout))
  until "$@"; do
    (( SECONDS >= end )) && return 1
    sleep 2
  done
}

process_deployed() {
  curl -sf -X POST "$CAMUNDA/v2/process-definitions/search" -H 'Content-Type: application/json' \
    -d '{"filter":{"processDefinitionId":"openplatform-work-item-processing"}}' | jq -e '.items | length > 0' >/dev/null &&
  curl -sf -X POST "$CAMUNDA/v2/decision-definitions/search" -H 'Content-Type: application/json' \
    -d '{"filter":{"decisionDefinitionId":"openplatform-specification-evaluation"}}' | jq -e '.items | length > 0' >/dev/null
}
if wait_for 60 process_deployed; then
  VERSION=$(curl -sf -X POST "$CAMUNDA/v2/process-definitions/search" -H 'Content-Type: application/json' \
    -d '{"filter":{"processDefinitionId":"openplatform-work-item-processing"}}' | jq -r '[.items[].version] | max')
  record PASS "BPMN/DMN bereitgestellt" "openplatform-work-item-processing Version ${VERSION}, DMN openplatform-specification-evaluation"
else
  record FAIL "BPMN/DMN bereitgestellt"
fi

HEALTH=$(curl -sf "$APP/actuator/health")
if [[ "$(jq -r '.status' <<<"$HEALTH" 2>/dev/null)" == "UP" ]]; then
  record PASS "Anwendung gesund" "GET /actuator/health = UP ($(jq -r '.components | keys | join(", ")' <<<"$HEALTH"))"
else
  record FAIL "Anwendung gesund" "$HEALTH"
fi

# --- Business process ------------------------------------------------------------------------------------------------
ORDER='{"title":"Projektwebsite erstellen","description":"Erstelle eine Website mit Kontaktformular.","acceptanceCriteria":["Die Startseite ist erreichbar.","Das Kontaktformular prüft Pflichtfelder."]}'
RESPONSE=$(curl -s -w '\n%{http_code}' -X POST "$APP/api/v1/work-items" -H 'Content-Type: application/json' -d "$ORDER")
CODE=$(tail -n1 <<<"$RESPONSE"); BODY=$(sed '$d' <<<"$RESPONSE")
ID=$(jq -r '.id // empty' <<<"$BODY" 2>/dev/null)
if [[ "$CODE" == "201" && -n "$ID" ]]; then
  record PASS "Auftrag anlegen" "POST /api/v1/work-items -> 201, id=$ID, status=$(jq -r .status <<<"$BODY")"
else
  record FAIL "Auftrag anlegen" "HTTP $CODE $BODY"
  skip_rest "kein Auftrag angelegt" "Prozess gestartet" "Worker ausgeführt / Ergebnis" "Ergebnis persistent" "Idempotenz" "Neustart ohne Datenverlust"
fi

get_item() { curl -sf "$APP/api/v1/work-items/$ID"; }
is_terminal() { get_item | jq -e '.status | IN("COMPLETED","REJECTED","FAILED")' >/dev/null; }
has_process() { get_item | jq -e '.process.processInstanceKey != null' >/dev/null; }

if wait_for 60 has_process; then
  PIK=$(get_item | jq -r '.process.processInstanceKey')
  record PASS "Prozess gestartet" "processInstanceKey=$PIK"
else
  record FAIL "Prozess gestartet" "$(get_item)"
fi

if wait_for 120 is_terminal; then
  ITEM=$(get_item)
  STATUS=$(jq -r .status <<<"$ITEM")
  PI_STATE=$(curl -sf -X POST "$CAMUNDA/v2/process-instances/search" -H 'Content-Type: application/json' \
    -d "{\"filter\":{\"processInstanceKey\":\"${PIK:-0}\"}}" | jq -r '.items[0].state // "unbekannt"')
  if [[ "$STATUS" == "COMPLETED" && "$(jq -r .result.decision <<<"$ITEM")" == "APPROVED" ]]; then
    record PASS "Worker ausgeführt / Ergebnis" "status=COMPLETED, decision=APPROVED, Anforderungen=$(jq '.result.specification.requirements | length' <<<"$ITEM"), Camunda-Instanz=$PI_STATE"
  else
    record FAIL "Worker ausgeführt / Ergebnis" "status=$STATUS, Camunda-Instanz=$PI_STATE"
  fi
else
  record FAIL "Worker ausgeführt / Ergebnis" "kein Endstatus nach 120 s: $(get_item)"
fi

DB_ROW=$(psql_app "SELECT status || ',' || result_decision || ',' || (result_specification IS NOT NULL) FROM work_item WHERE id = '$ID'")
if [[ "$DB_ROW" == "COMPLETED,APPROVED,true" ]]; then
  record PASS "Ergebnis persistent" "work_item: $DB_ROW"
else
  record FAIL "Ergebnis persistent" "work_item: $DB_ROW"
fi

KEY="smoke-${TIMESTAMP}"
C1=$(curl -s -o /dev/null -w '%{http_code}' -X POST "$APP/api/v1/work-items" -H 'Content-Type: application/json' -H "Idempotency-Key: $KEY" -d "$ORDER")
R2=$(curl -s -w '\n%{http_code}' -X POST "$APP/api/v1/work-items" -H 'Content-Type: application/json' -H "Idempotency-Key: $KEY" -d "$ORDER")
C2=$(tail -n1 <<<"$R2")
COUNT=$(psql_app "SELECT count(*) FROM work_item WHERE idempotency_key = '$KEY'")
if [[ "$C1" == "201" && "$C2" == "200" && "$COUNT" == "1" ]]; then
  record PASS "Idempotenz" "1. Aufruf 201, Wiederholung 200, 1 Datensatz"
else
  record FAIL "Idempotenz" "codes=$C1/$C2, Datensätze=$COUNT"
fi

# --- Restart without data loss ---------------------------------------------------------------------------------------
BEFORE=$(get_item | jq -c '{id, status, result: .result.decision, pik: .process.processInstanceKey}')
docker compose down >/dev/null 2>&1   # containers are removed, volumes are kept
if docker compose up -d --wait --wait-timeout 300 >>"smoke-results/compose-${TIMESTAMP}.log" 2>&1; then
  AFTER=$(get_item | jq -c '{id, status, result: .result.decision, pik: .process.processInstanceKey}')
  PI_AFTER=$(curl -sf -X POST "$CAMUNDA/v2/process-instances/search" -H 'Content-Type: application/json' \
    -d "{\"filter\":{\"processInstanceKey\":\"${PIK:-0}\"}}" | jq -r '.items[0].state // "nicht gefunden"')
  if [[ -n "$AFTER" && "$BEFORE" == "$AFTER" ]]; then
    record PASS "Neustart ohne Datenverlust" "docker compose down/up: $AFTER, Camunda-Instanz=$PI_AFTER"
  else
    record FAIL "Neustart ohne Datenverlust" "vorher=$BEFORE nachher=$AFTER"
  fi
else
  record FAIL "Neustart ohne Datenverlust" "Neustart fehlgeschlagen"
fi

finish
