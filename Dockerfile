# syntax=docker/dockerfile:1

ARG PYTHON_IMAGE=python:3.14-slim-bookworm

FROM ${PYTHON_IMAGE} AS builder

# Use a pinned uv version for the build.
COPY --from=ghcr.io/astral-sh/uv:0.13.9 /uv /usr/local/bin/uv

ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_PYTHON_DOWNLOADS=never \
    UV_LINK_MODE=copy

WORKDIR /build

# Cache third-party dependencies separately from application source changes.
COPY pyproject.toml uv.lock README.md ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev --no-install-project --python /usr/local/bin/python

# Install the application as a regular package inside the virtual environment.
COPY src/ ./src/
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev --no-editable --python /usr/local/bin/python


FROM ${PYTHON_IMAGE} AS runtime

ENV PATH="/opt/venv/bin:${PATH}" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

WORKDIR /app

# Keep the installed application read-only for the runtime user.
RUN groupadd --gid 10001 reelshelf \
    && useradd --uid 10001 --gid 10001 --create-home reelshelf

COPY --from=builder /opt/venv /opt/venv
COPY alembic.ini ./
COPY migrations/ ./migrations/
COPY scripts/compose_start.py ./compose_start.py

# Prepare a private directory for the development signing key.
RUN install -d -m 0700 -o 10001 -g 10001 /var/lib/reelshelf

USER 10001:10001

EXPOSE 8000

CMD ["uvicorn", "reelshelf.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]