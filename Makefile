# EVENTFLOW developer entry points. Prerequisites: docs/SETUP.md (Docker, uv, Node 22, Python 3.13).
SHELL := /bin/bash
.DEFAULT_GOAL := help
-include .env
export

UV ?= uv
COMPOSE ?= docker compose
TEST_DB_URL ?= postgresql://eventflow:$(POSTGRES_PASSWORD)@127.0.0.1:$(or $(EVENTFLOW_DB_PORT),5433)/postgres

.PHONY: help env up down migrate seed dev lint test test-unit e2e verify perf backup-check openapi clean

help: ## List targets
	@grep -E '^[a-z-]+:.*##' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-14s %s\n", $$1, $$2}'

env: ## Create .env with random local credentials
	./scripts/init-env.sh

up: env ## Build and start web, api, worker and db
	$(COMPOSE) up -d --build --wait

down: ## Stop the stack (data volume is kept)
	$(COMPOSE) down

migrate: ## Apply database migrations
	$(COMPOSE) run --rm migrate

seed: ## Load synthetic users and the reference wedding
	$(COMPOSE) run --rm -e SEED_PASSWORD api eventflow-seed

dev: env ## Database in Docker, API/worker/web on the host with reload
	$(COMPOSE) up -d --wait db
	DATABASE_URL=postgresql://eventflow:$(POSTGRES_PASSWORD)@127.0.0.1:$(or $(EVENTFLOW_DB_PORT),5433)/eventflow \
	  $(UV) run eventflow-migrate
	./scripts/dev.sh

lint: ## Static checks (ruff, mypy, TypeScript, ESLint)
	$(UV) run --locked ruff check .
	$(UV) run --locked mypy
	cd apps/web && npm run --silent lint && npm run --silent typecheck

test-unit: ## Unit tests without a database
	$(UV) run --locked pytest tests/unit tests/contract -q

test: env ## Unit, contract and PostgreSQL integration tests
	$(COMPOSE) up -d --wait db
	EVENTFLOW_TEST_DATABASE_URL=$(TEST_DB_URL) $(UV) run --locked pytest -q

e2e: up ## Browser tests (desktop and mobile) against the running stack
	$(COMPOSE) run --rm -e SEED_PASSWORD api eventflow-seed --force >/dev/null
	cd tests/e2e && npm ci --silent && npx playwright test

verify: lint test e2e ## Full gate: lint, tests, browser tests
	@echo "verify: all gates passed"

perf: env ## Solver and pipeline measurements (30 runs, 50 activities, 15 resources)
	$(COMPOSE) up -d --wait db
	EVENTFLOW_TEST_DATABASE_URL=$(TEST_DB_URL) $(UV) run --locked pytest -m perf -q -s tests/perf

backup-check: ## Dump the database and restore it into an isolated database
	./scripts/backup-restore-check.sh

openapi: ## Export OpenAPI and regenerate the typed web client
	$(UV) run --locked python -m eventflow_api.openapi > apps/web/src/api/openapi.json
	cd apps/web && npm run --silent gen:api

clean: ## Remove the stack including the data volume
	$(COMPOSE) down -v
