from uuid import UUID

from fastapi import FastAPI
from fastapi.testclient import TestClient
from pytest import MonkeyPatch
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine


def test_liveness_returns_ok(client: TestClient) -> None:
    response = client.get("/health/live")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_each_request_has_a_unique_correlation_id(client: TestClient) -> None:
    first = client.get("/health/live")
    second = client.get("/health/live")

    first_id = UUID(first.headers["X-Correlation-ID"])
    second_id = UUID(second.headers["X-Correlation-ID"])

    assert first_id.version == 4
    assert second_id.version == 4
    assert first_id != second_id


def test_unknown_route_has_a_correlation_id(client: TestClient) -> None:
    response = client.get("/this-route-does-not-exist")

    assert response.status_code == 404
    assert UUID(response.headers["X-Correlation-ID"]).version == 4


def test_database_failure_affects_only_readiness(
    app: FastAPI,
    client: TestClient,
    monkeypatch: MonkeyPatch,
) -> None:
    def fail_to_connect(self: AsyncEngine) -> None:
        raise SQLAlchemyError("Simulated database outage")

    engine: AsyncEngine = app.state.database.engine
    monkeypatch.setattr(type(engine), "connect", fail_to_connect)

    ready = client.get("/health/ready")
    live = client.get("/health/live")

    assert ready.status_code == 503
    assert ready.json() == {"status": "unavailable"}
    assert UUID(ready.headers["X-Correlation-ID"]).version == 4

    assert live.status_code == 200
    assert live.json() == {"status": "ok"}
