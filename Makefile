.DEFAULT_GOAL := help

UV_RUN := uv run --locked --group web --group test
FRONTEND := npm --prefix frontend-next
BACKEND := uvicorn backend.api:app --host 127.0.0.1 --port 7001
PYTHON_SOURCES := backend src/pizza_workshop scripts/start_web.py tests

.PHONY: help dev start stop backend-start frontend-start docker-build docker-up docker-down test test-cov smoke-test test-e2e lint type-check generate-types

help: ## Show workshop commands
	@awk 'BEGIN {FS = ":.*## "} /^[a-z-]+:.*## / {printf "  %-16s %s\n", $$1, $$2}' $(MAKEFILE_LIST)

dev: ## Install the locked Python and frontend dependencies
	uv sync --locked --group web --group test
	$(FRONTEND) ci

start: ## Start the API and browser app together
	$(UV_RUN) python scripts/start_web.py $(BACKEND) -- $(FRONTEND) run dev

stop: ## Stop the development servers started by make start in this checkout
	uv run --no-project python scripts/start_web.py --stop

backend-start: ## Start the API on port 7001
	$(UV_RUN) $(BACKEND)

frontend-start: ## Start the browser app on port 7000
	$(FRONTEND) run dev

docker-build: ## Build the workshop containers
	docker compose build

docker-up: ## Start the workshop containers with the current OpenShift login
	@test -f .env || { echo "Run scripts/init_env.sh to create the workshop .env."; exit 1; }
	@oc whoami --request-timeout=15s >/dev/null
	@set -eu; umask 077; \
		mkdir -p .workshop/compose; \
		config=$$(mktemp .workshop/compose/kubeconfig.XXXXXX); \
		trap 'rm -f "$$config"' EXIT; \
		oc config view --raw --minify --flatten > "$$config"; \
		mv "$$config" .workshop/compose/kubeconfig
	docker compose up --wait
	@echo "Workshop ready at http://127.0.0.1:7000"

docker-down: ## Stop the containers and remove the local kubeconfig copy
	docker compose down
	rm -f .workshop/compose/kubeconfig

test: ## Run the local Python test suite
	$(UV_RUN) python -m pytest

test-cov: ## Run the Python tests with coverage
	$(UV_RUN) python -m pytest --cov=backend --cov=pizza_workshop --cov-report=term-missing

smoke-test: ## Verify the API can start, run an action, and reset
	$(UV_RUN) python -m pytest -m smoke

test-e2e: ## Run the browser tests against an idle app and prepared cluster
	$(FRONTEND) exec -- playwright install chromium
	WORKSHOP_E2E=1 $(FRONTEND) run test:e2e

lint: ## Lint the Python and frontend code
	$(UV_RUN) ruff check $(PYTHON_SOURCES)
	$(FRONTEND) run lint

type-check: ## Check Python and TypeScript types
	$(UV_RUN) mypy backend src/pizza_workshop scripts/start_web.py
	$(FRONTEND) run typecheck

generate-types: ## Regenerate frontend API types from FastAPI
	@mkdir -p .workshop
	$(UV_RUN) python -c 'import json; from backend.api import app; print(json.dumps(app.openapi()))' > .workshop/web-openapi.json
	$(FRONTEND) run generate-types
