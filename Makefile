.PHONY: setup run format check test init-env dev

setup:
	uv sync --locked

run:
	uv run --locked uvicorn reelshelf.main:create_app --factory --reload

format:
	uv run --locked ruff check --fix .
	uv run --locked ruff format .

check:
	uv run --locked ruff check .
	uv run --locked ruff format --check .
	uv run --locked mypy src tests scripts
	$(MAKE) test

test:
	bash scripts/test_with_postgres.sh --cov=reelshelf --cov-report=term-missing --cov-fail-under=80

test-unit:
	uv run --locked pytest -q tests/services

test-sqlite:
	uv run --locked pytest -q -m sqlite

test-postgres:
	bash scripts/test_with_postgres.sh -q -m postgres

init-env:
	uv run --locked python scripts/init_env.py

dev:
	$(MAKE) setup
	$(MAKE) init-env
	$(MAKE) run


.PHONY: check-refresh
check-refresh:
	uv run --locked python scripts/check_refresh.py

.PHONY: inspect-sql
inspect-sql:
	RUN_QUERY_PLANS=1 bash scripts/test_with_postgres.sh -s -q tests/integration/test_query_plans.py


.PHONY: build-image check-image

build-image:
	docker build --tag reelshelf:local .

check-image: build-image
	bash scripts/check_image.sh


.PHONY: check-observability
check-observability:
	bash scripts/check_observability.sh