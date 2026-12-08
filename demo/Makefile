.DEFAULT_GOAL := help

DEMO_DIR := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
REPO_DIR := $(abspath $(DEMO_DIR)/..)
UV_RUN := cd "$(REPO_DIR)" && uv run --locked --group web --group test
FRONTEND := npm --prefix "$(DEMO_DIR)/frontend"
BACKEND := uvicorn demo.backend.api:app --host 127.0.0.1 --port 7001
COMPOSE := PIZZA_WORKSHOP_ROOT="$(REPO_DIR)" docker compose --project-directory "$(REPO_DIR)" -f "$(DEMO_DIR)/docker-compose.yml"
PYTHON_SOURCES := demo/backend src/pizza_workshop demo/scripts/start_web.py demo/tests
COMPOSE_STATE := $(REPO_DIR)/.workshop/compose

.PHONY: help dev start stop backend-start frontend-start docker-build docker-up docker-down test test-cov smoke-test test-e2e lint type-check generate-types

help: ## Show workshop commands
	@awk 'BEGIN {FS = ":.*## "} /^[a-z-]+:.*## / {printf "  %-16s %s\n", $$1, $$2}' "$(DEMO_DIR)/Makefile"

dev: ## Install the locked Python and frontend dependencies
	cd "$(REPO_DIR)" && uv sync --locked --group web --group test
	$(FRONTEND) ci

start: ## Sign in to OpenShift through a browser and start the app
	$(UV_RUN) python demo/scripts/start_web.py $(BACKEND) -- $(FRONTEND) run dev

stop: ## Stop the development servers started by make start in this checkout
	cd "$(REPO_DIR)" && uv run --no-project python demo/scripts/start_web.py --stop

backend-start: ## Start the API on port 7001
	$(UV_RUN) $(BACKEND)

frontend-start: ## Start the browser app on port 7000
	$(FRONTEND) run dev

docker-build: ## Build the workshop containers
	$(COMPOSE) build

docker-up: ## Start the workshop containers with the current OpenShift login
	@test -f "$(REPO_DIR)/.env" || { echo "Run scripts/init_env.sh from the repository root to create .env."; exit 1; }
	@oc whoami --request-timeout=15s >/dev/null
	@set -eu; umask 077; \
		mkdir -p "$(COMPOSE_STATE)"; \
		config=$$(mktemp "$(COMPOSE_STATE)/kubeconfig.XXXXXX"); \
		trap 'rm -f "$$config"' EXIT; \
		oc config view --raw --minify --flatten > "$$config"; \
		mv "$$config" "$(COMPOSE_STATE)/kubeconfig"
	$(COMPOSE) up --wait
	@echo "Workshop ready at http://127.0.0.1:7000"

docker-down: ## Stop the containers and remove the local kubeconfig copy
	$(COMPOSE) down
	rm -f "$(COMPOSE_STATE)/kubeconfig"

test: ## Run the local Python test suite
	$(UV_RUN) python -m pytest

test-cov: ## Run the Python tests with coverage
	$(UV_RUN) python -m pytest --cov=demo.backend --cov=pizza_workshop --cov-report=term-missing

smoke-test: ## Verify the API can start, run an action, and reset
	$(UV_RUN) python -m pytest -m smoke

test-e2e: ## Run the browser tests against an idle app and prepared cluster
	$(FRONTEND) exec -- playwright install chromium
	WORKSHOP_E2E=1 $(FRONTEND) run test:e2e

lint: ## Lint the Python and frontend code
	$(UV_RUN) ruff check $(PYTHON_SOURCES)
	$(FRONTEND) run lint

type-check: ## Check Python and TypeScript types
	$(UV_RUN) mypy demo/backend src/pizza_workshop demo/scripts/start_web.py
	$(FRONTEND) run typecheck

generate-types: ## Regenerate frontend API types from FastAPI
	@mkdir -p "$(REPO_DIR)/.workshop"
	$(UV_RUN) python -c 'import json; from demo.backend.api import app; print(json.dumps(app.openapi()))' > "$(REPO_DIR)/.workshop/web-openapi.json"
	$(FRONTEND) run generate-types
