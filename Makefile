.PHONY: install install-dev run run-worker test lint format typecheck migrate db-upgrade db-downgrade db-revision clean docker-up docker-down

# ── Setup ────────────────────────────────────────────────────────────────────

install:
	pip install -e ".[ai]"

install-dev:
	pip install -e ".[ai,dev]"

# ── Development ───────────────────────────────────────────────────────────────

run:
	uvicorn finoffer.main:app --host 0.0.0.0 --port 8000 --reload

run-worker:
	python -m finoffer.worker

# ── Tests ─────────────────────────────────────────────────────────────────────

test:
	pytest

test-cov:
	pytest --cov --cov-report=html

test-integration:
	pytest tests/integration/ -v

# ── Code Quality ──────────────────────────────────────────────────────────────

lint:
	ruff check src/ tests/

format:
	ruff format src/ tests/
	ruff check --fix src/ tests/

typecheck:
	mypy src/

check: lint typecheck

# ── Database ──────────────────────────────────────────────────────────────────

migrate:
	alembic upgrade head

db-upgrade:
	alembic upgrade head

db-downgrade:
	alembic downgrade -1

db-revision:
	@read -p "Migration message: " msg; alembic revision --autogenerate -m "$$msg"

db-history:
	alembic history --verbose

# ── Docker (local dev) ────────────────────────────────────────────────────────

docker-up:
	docker compose up -d

docker-down:
	docker compose down

docker-logs:
	docker compose logs -f

docker-build:
	docker compose build

# ── Cleanup ───────────────────────────────────────────────────────────────────

clean:
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name "*.pyc" -delete 2>/dev/null || true
	rm -rf .pytest_cache .mypy_cache .ruff_cache htmlcov .coverage
