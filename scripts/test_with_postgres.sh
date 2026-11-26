#!/usr/bin/env bash
set -euo pipefail

# Run from the repository root even when invoked from another directory.
cd "$(dirname "$0")/.."

compose=(docker compose -f compose.test.yaml)

# Always remove the test container, including after a failed migration or test.
trap '"${compose[@]}" down' EXIT
"${compose[@]}" up -d --wait db

address=$("${compose[@]}" port db 5432)
port=${address##*:}

export TEST_POSTGRES_URL="postgresql+asyncpg://reelshelf_test:test_only@127.0.0.1:${port}/reelshelf_test"

# Settings requires a JWT secret even though Alembic only uses the database URL.
# Supply both values to this command so a fresh checkout does not need a .env.
REELSHELF_DATABASE_URL="$TEST_POSTGRES_URL" \
REELSHELF_JWT_SECRET="local-test-only-secret-for-migrations-12345" \
    uv run --locked alembic upgrade head

# Forward pytest selectors, coverage options and file paths from Make.
uv run --locked pytest "$@"