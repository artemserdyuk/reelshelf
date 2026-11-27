#!/usr/bin/env bash
set -euo pipefail

api_port="$(docker compose port api 8000 | awk -F: 'NR == 1 { print $NF }')"
base_url="http://127.0.0.1:${api_port}"
work_dir="$(mktemp -d)"
trap 'rm -rf "$work_dir"' EXIT

curl -fsS \
  -D "$work_dir/headers" \
  -o "$work_dir/body" \
  "$base_url/health/ready"

request_id="$(
  awk 'tolower($1) == "x-correlation-id:" { sub(/\r$/, "", $2); print $2 }' \
    "$work_dir/headers"
)"

docker compose logs --no-color --no-log-prefix api > "$work_dir/api.log"

uv run --locked python - "$request_id" "$work_dir" <<'PY'
import json
import sys
from pathlib import Path
from uuid import UUID

request_id = sys.argv[1]
work_dir = Path(sys.argv[2])

assert UUID(request_id).version == 4, "Expected a UUIDv4 response header"
assert json.loads((work_dir / "body").read_text()) == {"status": "ok"}

events = []
for line in (work_dir / "api.log").read_text().splitlines():
    if request_id in line:
        event = json.loads(line)
        if event.get("correlation_id") == request_id:
            events.append(event)

completed = [event for event in events if event.get("event") == "http_request_completed"]
assert len(completed) == 1, f"Expected one completion event, got {completed}"
event = completed[0]
assert event["method"] == "GET"
assert event["route"] == "/health/ready"
assert event["status_code"] == 200
assert event["level"] == "info"
assert event["duration_ms"] >= 0

print(f"PASS: PostgreSQL answered and the JSON log matches request {request_id}")
PY