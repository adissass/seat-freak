.DEFAULT_GOAL := help
SHELL := /bin/sh

PYTHON ?= $(shell command -v python3.12 2>/dev/null || command -v python3 2>/dev/null)
VENV_PYTHON := backend/.venv/bin/python

.PHONY: help setup check env venv deps backend-deps frontend-deps db init-db migrate seed dev backend frontend stop browsers build test test-setup test-frontend test-backend test-checkout test-e2e

help:
	@printf '%s\n' \
	  'make setup         Configure .env, install dependencies, start DB, migrate and seed' \
	  'make dev           Run backend and frontend together (Ctrl+C stops both)' \
	  'make backend       Run the API separately on http://127.0.0.1:8000' \
	  'make frontend      Run the frontend separately on http://localhost:5173' \
	  'make test          Run setup, frontend and full backend tests' \
	  'make test-checkout Run frontend tests and PostgreSQL order/concurrency tests' \
	  'make browsers      Install the Playwright Chromium browser (one time)' \
	  'make test-e2e      Run desktop/mobile browser tests' \
	  'make build         Build the frontend for production' \
	  'make init-db       Start PostgreSQL, apply migrations and seed an empty database' \
	  'make migrate       Apply all database migrations' \
	  'make seed          Seed an empty database; preserve existing data' \
	  'make stop          Stop PostgreSQL; keep its data volume' \
	  'Override Python if needed: make setup PYTHON=python3.13'

# Recursive calls intentionally run sequentially, including under make -j.
setup: check
	@$(MAKE) --no-print-directory env
	@$(MAKE) --no-print-directory deps
	@$(MAKE) --no-print-directory init-db
	@printf '\nSetup complete. Run make dev, then open http://localhost:5173\n'

check:
	@command -v "$(PYTHON)" >/dev/null 2>&1 || { printf 'Install Python 3.12+ or set PYTHON=path/to/python.\n' >&2; exit 1; }
	@"$(PYTHON)" scripts/setup.py check

env:
	@"$(PYTHON)" scripts/setup.py env

venv:
	@"$(PYTHON)" scripts/setup.py python
	@if [ ! -x "$(VENV_PYTHON)" ]; then "$(PYTHON)" -m venv backend/.venv; fi
	@"$(VENV_PYTHON)" scripts/setup.py python

deps:
	@$(MAKE) --no-print-directory backend-deps
	@$(MAKE) --no-print-directory frontend-deps

backend-deps: venv
	"$(VENV_PYTHON)" -m pip install -r backend/requirements.txt

frontend-deps:
	npm --prefix frontend ci --include=dev

db:
	docker compose up -d db
	@"$(PYTHON)" scripts/setup.py wait-db

init-db: db
	@$(MAKE) --no-print-directory env
	@$(MAKE) --no-print-directory migrate
	@$(MAKE) --no-print-directory seed

migrate:
	"$(VENV_PYTHON)" -m alembic upgrade head

seed:
	"$(VENV_PYTHON)" -m backend.cli seed

dev: init-db
	"$(PYTHON)" scripts/dev.py

backend: init-db
	"$(VENV_PYTHON)" -m uvicorn backend.main:app --reload

frontend:
	npm --prefix frontend run dev

stop:
	docker compose stop db

browsers:
	cd frontend && npx playwright install chromium

build:
	npm --prefix frontend run build

test:
	@$(MAKE) --no-print-directory test-setup
	@$(MAKE) --no-print-directory test-frontend
	@$(MAKE) --no-print-directory test-backend

test-setup:
	"$(PYTHON)" -m unittest discover -s scripts/tests -v

test-frontend:
	npm --prefix frontend test

test-backend: db
	"$(VENV_PYTHON)" -m pytest

test-checkout: db
	@$(MAKE) --no-print-directory test-frontend
	"$(VENV_PYTHON)" -m pytest --no-cov backend/tests/api/test_order_idempotency.py backend/tests/stress/test_concurrency.py

test-e2e:
	npm --prefix frontend run test:e2e
