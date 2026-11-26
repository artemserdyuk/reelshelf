import asyncio
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import insert, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from reelshelf.api.dependencies import get_current_user, get_db_session
from reelshelf.core.config import Settings
from reelshelf.db.models import Base, UserRow, WatchlistEntryRow
from reelshelf.domain.entities import User
from reelshelf.main import create_app

pytestmark = pytest.mark.sqlite

OWNER = UUID(int=1)
OTHER = UUID(int=2)
NOW = datetime(2026, 1, 1, tzinfo=UTC)


async def seed_database(url: str) -> None:
    engine = create_async_engine(url)
    try:
        async with engine.begin() as connection:
            await connection.execute(text("PRAGMA foreign_keys=ON"))
            await connection.run_sync(Base.metadata.create_all)

            # Seed deterministic IDs so equal timestamps exercise the tie-breaker.
            await connection.execute(
                insert(UserRow),
                [
                    {
                        "id": user_id,
                        "username": name,
                        "password_hash": "test-hash",
                        "created_at": NOW,
                    }
                    for user_id, name in [(OWNER, "alex"), (OTHER, "maria")]
                ],
            )

            await connection.execute(
                insert(WatchlistEntryRow),
                [
                    {
                        "id": UUID(int=entry_id),
                        "user_id": owner,
                        "title": title,
                        "status": status,
                        "rating": rating,
                        "release_year": None,
                        "created_at": NOW,
                        "updated_at": NOW,
                    }
                    for entry_id, owner, title, status, rating in [
                        (101, OWNER, "Dune", "watched", 9),
                        (102, OWNER, "Arrival", "watched", None),
                        (103, OWNER, "Interstellar", "planned", None),
                        (104, OTHER, "Dune", "watched", 3),
                    ]
                ],
            )
    finally:
        await engine.dispose()


def test_owner_page_and_summary(tmp_path: Path, settings: Settings) -> None:
    url = f"sqlite+aiosqlite:///{tmp_path / 'entries.db'}"
    asyncio.run(seed_database(url))

    # Use a fresh app, without the in-memory repository overrides from Goal 7.
    app = create_app(settings=settings)
    engine = create_async_engine(url, poolclass=NullPool)
    sessions = async_sessionmaker(engine, expire_on_commit=False)

    async def sqlite_session() -> AsyncIterator[AsyncSession]:
        async with sessions.begin() as session:
            await session.execute(text("PRAGMA foreign_keys=ON"))
            yield session

    def current_owner() -> User:
        return User(
            id=OWNER,
            username="alex",
            password_hash="test-hash",
            created_at=NOW,
        )

    app.dependency_overrides[get_db_session] = sqlite_session
    app.dependency_overrides[get_current_user] = current_owner

    try:
        with TestClient(app) as client:
            page = client.get(
                "/api/v1/entries",
                params={"status": "watched", "limit": 1, "offset": 1},
            )
            assert page.status_code == 200
            body = page.json()
            assert body["total"] == 2
            assert [item["id"] for item in body["items"]] == [str(UUID(int=101))]

            empty_page = client.get(
                "/api/v1/entries",
                params={"status": "watched", "limit": 1, "offset": 50},
            )
            assert empty_page.status_code == 200
            assert empty_page.json()["items"] == []
            assert empty_page.json()["total"] == 2

            summary = client.get("/api/v1/entries/summary")
            assert summary.status_code == 200
            assert summary.json() == {
                "total": 3,
                "planned": 1,
                "watched": 2,
                "average_rating": 9.0,
            }
    finally:
        asyncio.run(engine.dispose())
