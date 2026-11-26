import asyncio
import os
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest

from reelshelf.db.session import Database, build_database
from reelshelf.domain.entities import RefreshSession, User
from reelshelf.repositories.sql_refresh_sessions import SqlRefreshSessionRepository
from reelshelf.repositories.sql_users import SqlUserRepository

pytestmark = pytest.mark.postgres


@pytest.fixture
async def pg_database() -> AsyncIterator[Database]:
    # The test runner supplies the URL of its own disposable container.
    url = os.environ.get("TEST_POSTGRES_URL")
    if not url:
        pytest.fail("Run PostgreSQL tests with make test-postgres or make check.")

    database = build_database(url)
    try:
        yield database
    finally:
        await database.engine.dispose()


@pytest.fixture
async def original(pg_database: Database) -> RefreshSession:
    now = datetime.now(UTC)
    owner = User(
        id=uuid4(),
        username=f"pg-{uuid4().hex[:16]}",
        password_hash="test-hash",
        created_at=now,
    )
    original = RefreshSession(
        jti=uuid4(),
        family_id=uuid4(),
        user_id=owner.id,
        expires_at=now + timedelta(days=1),
    )

    # Commit the setup so independent transactions can read the original token.
    async with pg_database.sessions.begin() as session:
        await SqlUserRepository(session).add(owner)
        await SqlRefreshSessionRepository(session).add(original)
    return original


async def test_concurrent_rotation_revokes_the_winner(
    pg_database: Database,
    original: RefreshSession,
) -> None:
    first_id, second_id = uuid4(), uuid4()
    start = asyncio.Barrier(2)

    async def rotate_once(successor_id: UUID) -> bool:
        async with pg_database.sessions.begin() as session:
            repository = SqlRefreshSessionRepository(session)
            await start.wait()
            return await repository.rotate(
                original.jti,
                user_id=original.user_id,
                new_jti=successor_id,
                now=datetime.now(UTC),
            )

    outcomes = await asyncio.wait_for(
        asyncio.gather(rotate_once(first_id), rotate_once(second_id)),
        timeout=15,
    )
    assert sorted(outcomes) == [False, True]

    # A fresh transaction observes only committed changes.
    async with pg_database.sessions.begin() as session:
        repository = SqlRefreshSessionRepository(session)
        candidates = [
            await repository.get_by_jti(first_id),
            await repository.get_by_jti(second_id),
        ]
        created = [item for item in candidates if item is not None]
        assert len(created) == 1
        assert created[0].family_id == original.family_id
        assert created[0].expires_at == original.expires_at
        assert created[0].revoked_at is not None


async def test_failed_successor_insert_rolls_back_consumption(
    pg_database: Database,
    original: RefreshSession,
) -> None:
    # Reuse the existing primary key to force a successor ID collision.
    with pytest.raises(RuntimeError, match="Generated refresh token ID already exists"):
        async with pg_database.sessions.begin() as session:
            repository = SqlRefreshSessionRepository(session)
            await repository.rotate(
                original.jti,
                user_id=original.user_id,
                new_jti=original.jti,
                now=datetime.now(UTC),
            )

    async with pg_database.sessions.begin() as session:
        saved = await SqlRefreshSessionRepository(session).get_by_jti(original.jti)
        assert saved is not None
        assert saved.used_at is None
        assert saved.revoked_at is None
