# MealMind developer commands. Run `make help` for the list.
# Every target sources scripts/env.sh so caches/tools stay inside the repository.

SHELL := /bin/bash
.SHELLFLAGS := -eu -o pipefail -c
.DEFAULT_GOAL := help

ROOT := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
ENV := source "$(ROOT)/scripts/env.sh" &&
# Only these public, non-secret map settings are passed to Next.js (inlined into the bundle).
WEB_PUBLIC_ENV = NEXT_PUBLIC_MAP_TILE_URL="$(NEXT_PUBLIC_MAP_TILE_URL)" \
  NEXT_PUBLIC_MAP_ATTRIBUTION="$(NEXT_PUBLIC_MAP_ATTRIBUTION)"
COMPOSE := docker compose --env-file "$(ROOT)/.env" -f "$(ROOT)/infra/compose.yaml"

# Load .env (if present) as *make* variables. They are deliberately NOT exported wholesale:
# secrets (DATABASE_URL, POSTGRES_PASSWORD, ...) must not leak into the environment of pnpm,
# Next.js, Playwright or other tools. FastAPI reads .env itself; Compose uses --env-file.
# Only the non-secret values the web tooling needs are exported below.
# Recipes are prefixed with @ so commands (which may contain URLs) are never echoed.
-include .env
API_PORT ?= 8000
WEB_PORT ?= 3000
API_INTERNAL_URL ?= http://127.0.0.1:$(API_PORT)
export API_PORT WEB_PORT API_INTERNAL_URL

.PHONY: help setup bootstrap env install e2e-install \
	db-up db-down db-logs db-psql db-status db-reset \
	migrate migrate-test migration migrate-history seed seed-test data-validate \
	seed-demo demo-reset demo-stats rec-eval survey-build survey-check \
	ml-train ml-train-test ml-train-e2e ml-models ml-activate ml-deactivate ml-rollback ml-real-check \
	dev api web stop \
	lint format typecheck test test-api test-ml test-web test-db e2e build check \
	audit audit-deps audit-git

help: ## Show available commands
	@grep -hE '^[a-zA-Z0-9_-]+:.*## ' "$(ROOT)/Makefile" | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-16s\033[0m %s\n", $$1, $$2}'

## ---------- Setup ----------
setup: bootstrap env install ## One-time setup: tools, .env, dependencies

bootstrap: ## Install pinned pnpm + uv into .tools/ (repo-local, no global installs)
	@"$(ROOT)/scripts/bootstrap-tools.sh"

env: ## Create/complete .env with generated local secrets (existing values are kept)
	@python3 "$(ROOT)/scripts/ensure_env.py"

install: ## Install JS (pnpm) and Python (uv) deps from lockfiles (frozen; policy-verified)
	@$(ENV) pnpm install --frozen-lockfile
	@$(ENV) uv sync --locked

e2e-install: ## Download Playwright Chromium into .cache/ms-playwright
	@$(ENV) pnpm --filter @mealmind/web e2e:install

## ---------- Database ----------
db-up: ## Start PostgreSQL/PostGIS and wait until healthy
	@mkdir -p .data/postgres
	@$(COMPOSE) up -d --build --wait db
	@$(COMPOSE) ps db

db-down: ## Stop the database container (data is kept in .data/postgres)
	@$(COMPOSE) down

db-status: ## Show database container status
	@$(COMPOSE) ps

db-logs: ## Follow database logs
	@$(COMPOSE) logs -f db

db-psql: ## Open psql in the database container
	@$(COMPOSE) exec db psql -U "$(POSTGRES_USER)" -d "$(POSTGRES_DB)"

db-reset: ## DESTRUCTIVE: delete local DB data. Requires CONFIRM=1
	@if [ "$${CONFIRM:-}" != "1" ]; then echo "Refusing: run 'make db-reset CONFIRM=1' to delete .data/postgres"; exit 1; fi
	@$(COMPOSE) down
	@rm -rf "$(ROOT)/.data/postgres"
	@echo "Local database data removed. Run 'make db-up && make migrate'."

## ---------- Migrations ----------
migrate: ## Apply Alembic migrations to the dev database
	@cd services/api && $(ENV) uv run alembic upgrade head

migrate-test: ## Apply Alembic migrations to the test database
	@cd services/api && $(ENV) DATABASE_URL="$(TEST_DATABASE_URL)" uv run alembic upgrade head

migration: ## Create a migration: make migration m="describe change"
	@if [ -z "$${m:-}" ]; then echo 'Usage: make migration m="describe change"'; exit 1; fi
	@cd services/api && $(ENV) uv run alembic revision --autogenerate -m "$$m"

data-validate: ## Offline CSV check: make data-validate kind=food_places file=data/processed/x.csv
	@if [ -z "$${kind:-}" ] || [ -z "$${file:-}" ]; then echo 'Usage: make data-validate kind=<campus_areas|food_places|menu_items|field_observations> file=<path>'; exit 2; fi
	@cd services/api && $(ENV) uv run python -m mealmind_api.modules.data_import validate --kind "$$kind" "$(ROOT)/$$file"

osm-food-places: ## One OpenStreetMap request -> draft data/processed/osm/food_places_osm_<date>.csv for review (never imported automatically)
	@cd services/api && $(ENV) uv run python -m mealmind_api.modules.data_import osm-food-places $(if $(json),--from-json "$(ROOT)/$(json)",)

osm-review: ## Apply review decisions: make osm-review draft=data/processed/osm/x.csv decisions=data/processed/osm/review.csv [default=publish]
	@cd services/api && $(ENV) uv run python -m mealmind_api.modules.data_import osm-apply-review "$(ROOT)/$(draft)" "$(ROOT)/$(decisions)" $(if $(default),--default $(default),)

data-import: ## Import like Admin > Imports: make data-import kind=food_places file=data/osm/x.csv admin=EMAIL [commit=1]
	@if [ -z "$${kind:-}" ] || [ -z "$${file:-}" ] || [ -z "$${admin:-}" ]; then echo 'Usage: make data-import kind=<kind> file=<path> admin=<admin email> [commit=1]'; exit 2; fi
	@cd services/api && $(ENV) uv run python -m mealmind_api.modules.data_import import --kind "$$kind" "$(ROOT)/$$file" --admin-email "$$admin" $(if $(commit),--commit,)

seed: ## Idempotent SYNTHETIC dev data: [DEV] departments, halls, 3 test accounts, places + menus
	@cd services/api && $(ENV) SEED_ACCOUNT_PASSWORD="$(SEED_ACCOUNT_PASSWORD)" uv run python -m mealmind_api.seed

seed-test: ## Same synthetic seed, into the test database
	@cd services/api && $(ENV) DATABASE_URL="$(TEST_DATABASE_URL)" SEED_ACCOUNT_PASSWORD="$(SEED_ACCOUNT_PASSWORD)" uv run python -m mealmind_api.seed

seed-demo: ## Deterministic SYNTHETIC demo dataset (80 places, 2,000 reviews); show it with DEMO_MODE=true
	@cd services/api && $(ENV) uv run python -m mealmind_api.modules.demo seed $(if $(seed),--seed $(seed),) $(if $(force),--force,)

demo-reset: ## Remove every demo row (never real data or `make seed` fixtures; refuses if real data depends on it)
	@cd services/api && $(ENV) uv run python -m mealmind_api.modules.demo reset

demo-stats: ## Print the demo dataset's distribution statistics (no writes)
	@cd services/api && $(ENV) uv run python -m mealmind_api.modules.demo stats

survey-build: ## Rebuild the committed survey summary from data/raw/survey/ (git-ignored raw export)
	@cd services/api && $(ENV) uv run python -m mealmind_api.modules.survey build

survey-check: ## Verify the committed survey summary matches the raw export (skips if absent)
	@cd services/api && $(ENV) uv run python -m mealmind_api.modules.survey check

rec-eval: ## Evaluate the recommendation engine vs baselines on SYNTHETIC data -> artifacts/reports/
	@cd services/api && $(ENV) uv run python -m mealmind_api.modules.recommendations.evaluate $(if $(seed),--seed $(seed),)

ML_CLI := uv run python -m mealmind_api.modules.recommendations.ml.cli

ml-train: ## Train + compare rankers on SYNTHETIC data -> artifacts/models/<version>; activate if it passes the gate
	@cd services/api && $(ENV) $(ML_CLI) train --activate $(if $(reuse),--reuse,)

ml-train-test: ## Same against the TEST database, reusing an identical existing version (used by `make e2e`)
	@cd services/api && $(ENV) DATABASE_URL="$(TEST_DATABASE_URL)" $(ML_CLI) train --activate --reuse

ml-train-e2e: ## For `make e2e`: train + evaluate on the TEST DB, then always serve the weighted engine
	@cd services/api && $(ENV) status=0; \
	  DATABASE_URL="$(TEST_DATABASE_URL)" $(ML_CLI) train --reuse || status=$$?; \
	  if [ $$status -ne 0 ] && [ $$status -ne 3 ]; then exit $$status; fi; \
	  echo "E2E runs with the weighted engine whatever the gate result (docs/ML_EVALUATION.md 3.6)."; \
	  DATABASE_URL="$(TEST_DATABASE_URL)" $(ML_CLI) deactivate --reason "e2e: weighted engine by design"

ml-models: ## List model versions and the active one
	@cd services/api && $(ENV) $(ML_CLI) list

ml-activate: ## Activate a model version: make ml-activate version=ranker-...
	@if [ -z "$${version:-}" ]; then echo 'Usage: make ml-activate version=<version>'; exit 2; fi
	@cd services/api && $(ENV) $(ML_CLI) activate "$$version"

ml-deactivate: ## Turn learned ranking off (the weighted engine serves)
	@cd services/api && $(ENV) $(ML_CLI) deactivate

ml-rollback: ## Re-activate the previously active model version
	@cd services/api && $(ENV) $(ML_CLI) rollback

ml-real-check: ## Count REAL consented interaction data vs. the minimum for a real-data experiment (never trains)
	@cd services/api && $(ENV) $(ML_CLI) real-data-check

migrate-history: ## Show migration history and current revision
	@cd services/api && $(ENV) uv run alembic history && $(ENV) uv run alembic current

## ---------- Run ----------
api: ## Run FastAPI with reload on http://127.0.0.1:$(API_PORT)
	@cd services/api && $(ENV) uv run uvicorn mealmind_api.main:app --reload --host 127.0.0.1 --port $(API_PORT) --timeout-keep-alive 65

web: ## Run Next.js dev server on http://127.0.0.1:$(WEB_PORT)
	@$(ENV) $(WEB_PUBLIC_ENV) pnpm --filter @mealmind/web dev

dev: db-up ## Start DB, API and web together (Ctrl-C stops API + web)
	@$(ENV) trap 'kill 0' INT TERM EXIT; \
	  (cd services/api && uv run uvicorn mealmind_api.main:app --reload --host 127.0.0.1 --port $(API_PORT) --timeout-keep-alive 65) & \
	  $(WEB_PUBLIC_ENV) pnpm --filter @mealmind/web dev & \
	  wait

stop: db-down ## Stop the database (stop dev servers with Ctrl-C)

## ---------- Quality ----------
lint: ## Lint: ESLint + Prettier check + Ruff
	@$(ENV) pnpm --filter @mealmind/web lint
	@$(ENV) pnpm --filter @mealmind/web format:check
	@$(ENV) uv run ruff check .
	@$(ENV) uv run ruff format --check .

format: ## Auto-format: Prettier + Ruff
	@$(ENV) pnpm --filter @mealmind/web format
	@$(ENV) uv run ruff check --fix .
	@$(ENV) uv run ruff format .

typecheck: ## Type-check: tsc (strict) + mypy (strict)
	@$(ENV) pnpm --filter @mealmind/web typecheck
	@$(ENV) uv run mypy

test: test-api test-ml test-web ## Unit tests (no database required)

test-api: ## pytest for the API (DB tests skipped)
	@cd services/api && $(ENV) uv run pytest

test-ml: ## pytest for the ML package
	@cd ml && $(ENV) uv run pytest

test-web: ## Vitest unit tests
	@$(ENV) pnpm --filter @mealmind/web test

test-db: ## Database smoke tests (needs `make db-up`)
	@cd services/api && $(ENV) MEALMIND_RUN_DB_TESTS=1 TEST_DATABASE_URL="$(TEST_DATABASE_URL)" uv run pytest -m db

E2E_API_PORT ?= 8100
E2E_WEB_PORT ?= 3100

e2e: db-up migrate-test seed-test ml-train-e2e ## Self-contained Playwright E2E on the TEST database (ports 8100/3100)
	@$(ENV) NEXT_DIST_DIR=.next-e2e API_INTERNAL_URL=http://127.0.0.1:$(E2E_API_PORT) \
	  pnpm --filter @mealmind/web build
	@$(ENV) NEXT_DIST_DIR=.next-e2e E2E_API_PORT=$(E2E_API_PORT) WEB_PORT=$(E2E_WEB_PORT) \
	  E2E_DATABASE_URL="$(TEST_DATABASE_URL)" E2E_SEED_PASSWORD="$(SEED_ACCOUNT_PASSWORD)" \
	  E2E_MAIL_DIR="$(ROOT)/.tmp/e2e-mail" \
	  pnpm --filter @mealmind/web e2e

build: ## Production build of the web app
	@$(ENV) $(WEB_PUBLIC_ENV) pnpm --filter @mealmind/web build

check: lint typecheck test survey-check build ## Everything that does not need the database

## ---------- Security ----------
audit: audit-deps audit-git ## Supply-chain + vulnerability + git-hygiene checks

audit-deps: ## Verify lockfiles against policy and scan for known vulnerabilities
	@$(ENV) pnpm install --frozen-lockfile
	@$(ENV) pnpm audit
	@$(ENV) uv lock --check
	@$(ENV) uv audit --locked --preview-features audit-command

audit-git: ## Fail if secrets, caches, tools, DB data or artifacts could be committed
	@"$(ROOT)/scripts/check-git-hygiene.sh"
