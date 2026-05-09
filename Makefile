.PHONY: help install test test-cov test-unit test-integration test-property lint format type-check pre-commit clean dev seed eval eval-offline eval-mock-llm benchmark-chunking bench check

# Use the project's venv binaries directly. macOS `make` runs each recipe
# line in a stripped-down `/bin/sh` whose PATH doesn't pick up an
# `activate`-modified PYTHON path, so plain `python` fails with
# "No such file or directory" even after `source venv/bin/activate`.
# Override at invocation time if your venv lives elsewhere:
#   make eval-offline PYTHON=/opt/homebrew/bin/python3
PYTHON ?= venv/bin/python
PIP    ?= venv/bin/pip

help:
	@echo "AI Study Platform - Development Commands"
	@echo ""
	@echo "Setup:"
	@echo "  make install          Install all dependencies"
	@echo "  make pre-commit       Install pre-commit hooks"
	@echo ""
	@echo "Testing:"
	@echo "  make test             Run all tests"
	@echo "  make test-cov         Run tests with coverage report"
	@echo "  make test-unit        Run unit tests only"
	@echo "  make test-integration Run integration tests only"
	@echo "  make test-property    Run property-based tests only"
	@echo ""
	@echo "Code Quality:"
	@echo "  make lint             Run linting checks"
	@echo "  make format           Format code with black"
	@echo "  make type-check       Run type checking with mypy"
	@echo ""
	@echo "Development:"
	@echo "  make dev              Start development environment"
	@echo "  make dev-pgbouncer    Start with PgBouncer connection pooling"
	@echo "  make dev-replica      Start with read replica"
	@echo "  make clean            Clean up generated files"
	@echo ""
	@echo "Database:"
	@echo "  make db-pool-stats    Show connection pool statistics"
	@echo "  make pgbouncer-auth   Generate PgBouncer authentication file"

eval:
	$(PYTHON) -m eval.run_eval

eval-offline:
	$(PYTHON) -m eval.run_eval --offline

eval-mock-llm:
	$(PYTHON) -m eval.run_eval --mock-llm

benchmark-chunking:
	$(PYTHON) -m eval.chunking_benchmark --save

install:
	$(PIP) install -r requirements.txt
	$(PIP) install -r requirements-dev.txt

pre-commit:
	pre-commit install
	@echo "Pre-commit hooks installed successfully!"

test:
	pytest

test-cov:
	pytest --cov --cov-report=html --cov-report=term
	@echo "Coverage report generated in htmlcov/index.html"

test-unit:
	pytest -m unit

test-integration:
	pytest -m integration

test-property:
	pytest -m property

lint:
	ruff check .
	black --check .

format:
	black .
	ruff check --fix .

type-check:
	mypy api workers models services --ignore-missing-imports

dev:
	docker compose up -d
	@echo ""
	@echo "Postgres + Redis are running. Next steps:"
	@echo "  1. cp .env.example .env   (then fill in API keys)"
	@echo "  2. pip install -r requirements.txt -r requirements-dev.txt"
	@echo "  3. DIRECT_DATABASE_URL=postgresql://postgres:postgres@localhost:5432/studyforesight $(PYTHON) -m alembic upgrade head"
	@echo "  4. uvicorn api.main:app --reload          # backend on :8000"
	@echo "  5. cd frontend && npm install && npm run dev  # frontend on :5173"

dev-pgbouncer:
	cd config && docker-compose -f docker-compose.pgbouncer.yml up -d
	@echo "Development environment with PgBouncer started!"
	@echo "PgBouncer is running on port 6432"
	@echo "Update DATABASE_URL to use port 6432 to connect through PgBouncer"
	@echo "Run 'uvicorn api.main:app --reload' to start the API server"

dev-replica:
	cd config && docker-compose -f docker-compose.pgbouncer.yml --profile with-replica up -d
	@echo "Development environment with read replica started!"
	@echo "Primary DB: localhost:5432"
	@echo "Replica DB: localhost:5433"
	@echo "PgBouncer: localhost:6432"
	@echo "Set DATABASE_READ_REPLICA_URL in .env to use read replica"
	@echo "Run 'uvicorn api.main:app --reload' to start the API server"

db-pool-stats:
	@$(PYTHON) -c "from models.database import get_pool_stats; import json; print(json.dumps(get_pool_stats(), indent=2))"

pgbouncer-auth:
	$(PYTHON) scripts/generate-pgbouncer-auth.py
	@echo "PgBouncer authentication file generated!"

seed: ## Seed the database with sample data for local development
	@$(PYTHON) scripts/seed_dev_data.py

bench:
	DIRECT_DATABASE_URL=$(DATABASE_URL) $(PYTHON) scripts/bench_vector_search.py

check:
	ruff check .
	black --check .
	mypy api workers models services --ignore-missing-imports
	pytest --tb=short -q

clean:
	find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name "*.pyc" -delete
	find . -type f -name "*.pyo" -delete
	find . -type d -name "*.egg-info" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name ".pytest_cache" -exec rm -rf {} + 2>/dev/null || true
	rm -rf htmlcov/
	rm -rf .coverage
	rm -rf coverage.xml
	@echo "Cleaned up generated files!"
