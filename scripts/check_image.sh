#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

image="reelshelf:local"
network="reelshelf-dev_default"
database_url="postgresql+asyncpg://reelshelf:reelshelf_local_only@db:5432/reelshelf"

# Confirm that the process runs as the expected non-root user.
uid=$(docker run --rm "$image" id -u)
test "$uid" = "10001"
echo "PASS: runtime UID is $uid."

# Check the installed package, development tools and migration files.
docker run --rm "$image" python -c '
from importlib.util import find_spec
from pathlib import Path
import reelshelf

assert reelshelf.__file__ is not None
assert Path(reelshelf.__file__).is_relative_to("/opt/venv")
assert all(find_spec(name) is None for name in ("pytest", "ruff", "mypy"))
assert Path("/app/alembic.ini").is_file()
assert any(Path("/app/migrations/versions").glob("*.py"))
assert not Path("/app/.env").exists()
assert not Path("/app/tests").exists()
print("PASS: application and migrations are present; development files are excluded.")
'

# Start the existing development database and wait for its health check.
docker compose up -d --wait db

# Pass local settings at runtime. Override the host-side database address.
run_options=(
    --network "$network"
    --env-file .env
    --env "REELSHELF_DATABASE_URL=$database_url"
)

# Verify that the database revision matches the revision packaged in the image.
head_revision=$(docker run --rm "$image" alembic heads | awk 'NR == 1 {print $1}')
current_revision=$(
    docker run --rm "${run_options[@]}" "$image" alembic current \
        | awk 'NR == 1 {print $1}'
)
test -n "$head_revision"
if [[ "$current_revision" != "$head_revision" ]]; then
    echo "Expected database revision $head_revision, got ${current_revision:-none}." >&2
    exit 1
fi
echo "PASS: PostgreSQL is reachable and its revision is $head_revision."

# Publish port 8000 on an available loopback port on the Mac.
container_id=$(docker run -d "${run_options[@]}" -p 127.0.0.1::8000 "$image")
trap 'docker rm -f "$container_id" >/dev/null' EXIT

binding=$(docker port "$container_id" 8000/tcp)
port=${binding##*:}
url="http://127.0.0.1:$port/health/live"

# Wait for Uvicorn to start, then validate the HTTP response body.
for attempt in {1..30}; do
    if body=$(curl -fsS --max-time 2 "$url" 2>/dev/null); then
        python3 -c \
            'import json, sys; assert json.loads(sys.argv[1]) == {"status": "ok"}' \
            "$body"
        echo "PASS: $url returned $body"
        exit 0
    fi
    sleep 1
done

docker logs "$container_id" >&2
echo "The API did not become live in time." >&2
exit 1