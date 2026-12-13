PYTHON ?= python3.12
VENV := backend/.venv
BIN := $(CURDIR)/$(VENV)/bin

.PHONY: env install db migrate seed dev test lint check e2e

env:
	@$(PYTHON) backend/scripts/make_env.py

$(VENV)/.installed: backend/pyproject.toml
	$(PYTHON) -m venv $(VENV)
	$(BIN)/pip install -q -e "backend[dev]"
	@touch $@

frontend/node_modules/.installed: frontend/package.json
	cd frontend && npm install
	@touch $@

install: $(VENV)/.installed frontend/node_modules/.installed

db: env
	docker compose up -d --wait db

migrate: install db
	cd backend && $(BIN)/alembic upgrade head

seed: migrate
	cd backend && $(BIN)/python -m app.seed.seed_data

dev: migrate
	@trap 'kill 0' INT TERM EXIT; \
	(cd backend && exec $(BIN)/uvicorn app.main:create_app --factory --reload --reload-dir app --host 127.0.0.1 --port 8000) & \
	(cd frontend && exec npm run dev) & \
	wait

test: install db
	cd backend && $(BIN)/pytest -c pyproject.toml
	cd frontend && npm test

lint: install
	cd backend && $(BIN)/ruff check --config pyproject.toml . ../tests
	cd backend && $(BIN)/ruff format --config pyproject.toml --check . ../tests
	cd backend && $(BIN)/mypy
	cd frontend && npm run typecheck && npm run lint

check: lint test

# Needs the browser once: cd frontend && npx playwright install chromium --only-shell
e2e: install db
	cd frontend && npm run e2e
