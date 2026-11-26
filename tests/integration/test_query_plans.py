import os
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

import pytest
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from reelshelf.db.models import RefreshSessionRow
from reelshelf.db.session import build_database
from reelshelf.domain.entities import EntryStatus
from reelshelf.repositories.sql_entries import SqlEntryRepository
from reelshelf.repositories.sql_refresh_sessions import SqlRefreshSessionRepository

SQL_DIR = Path(__file__).resolve().parents[2] / "docs" / "sql"

pytestmark = [
    pytest.mark.postgres,
    pytest.mark.skipif(
        os.environ.get("RUN_QUERY_PLANS") != "1",
        reason="Run the query experiment with make inspect-sql.",
    ),
]


def read_sql(name: str) -> str:
    return (SQL_DIR / name).read_text(encoding="utf-8").strip()


async def family_state(
    session: AsyncSession, family_id: UUID
) -> dict[UUID, datetime | None]:
    query = select(RefreshSessionRow.jti, RefreshSessionRow.revoked_at).where(
        RefreshSessionRow.family_id == family_id
    )
    return {jti: revoked for jti, revoked in (await session.execute(query)).all()}


async def test_repository_sql_and_execution_plans() -> None:
    database = build_database(os.environ["TEST_POSTGRES_URL"])
    database.engine.echo = True
    try:
        async with database.sessions.begin() as session:
            # This fixture contains only simple, semicolon-separated SQL statements.
            for statement in read_sql("seed_queries.sql").split(";"):
                if statement.strip():
                    await session.execute(text(statement))

            owner_id, family_id = (
                await session.execute(
                    text(
                        "SELECT md5('bench-user-1')::uuid, md5('bench-family-1')::uuid"
                    )
                )
            ).one()
            now = datetime(2026, 2, 1, tzinfo=UTC)
            params = {
                "owner_id": owner_id,
                "family_id": family_id,
                "status": "watched",
                "page_size": 20,
                "page_offset": 20,
                "revoked_at": now,
            }

            entries = SqlEntryRepository(session)
            refresh = SqlRefreshSessionRepository(session)

            page = await entries.list_for_user(
                owner_id, status=EntryStatus.WATCHED, limit=20, offset=20
            )
            summary = await entries.summary_for_user(owner_id)

            count = await session.scalar(text(read_sql("entries_count.sql")), params)
            rows = (
                (await session.execute(text(read_sql("entries_page.sql")), params))
                .mappings()
                .all()
            )
            stats = (
                (await session.execute(text(read_sql("entries_summary.sql")), params))
                .mappings()
                .one()
            )

            assert page.total == count == 100
            assert len(page.items) == len(rows) == 20
            assert [item.id for item in page.items] == [row["id"] for row in rows]
            assert summary.total == stats["total"] == 200
            assert summary.planned == stats["planned"] == 100
            assert summary.watched == stats["watched"] == 100
            assert summary.average_rating == float(stats["average_rating"]) == 8.0

            before = await family_state(session, family_id)
            assert len(before) == 20
            assert sum(value is None for value in before.values()) == 19

            # Restore the same starting state before each comparison.
            savepoint = await session.begin_nested()
            await refresh.revoke_family(family_id, now=now)
            orm_state = await family_state(session, family_id)
            await savepoint.rollback()

            savepoint = await session.begin_nested()
            await session.execute(text(read_sql("revoke_family.sql")), params)
            manual_state = await family_state(session, family_id)
            await savepoint.rollback()

            assert orm_state == manual_state
            assert all(
                orm_state[jti] == (old_value if old_value is not None else now)
                for jti, old_value in before.items()
            )
            assert await family_state(session, family_id) == before

            for filename in (
                "entries_count.sql",
                "entries_page.sql",
                "entries_summary.sql",
                "revoke_family.sql",
            ):
                # EXPLAIN ANALYZE executes UPDATE, so isolate each run.
                savepoint = await session.begin_nested()
                plan = await session.execute(
                    text("EXPLAIN (ANALYZE, BUFFERS) " + read_sql(filename)),
                    params,
                )
                print(f"\n--- {filename} ---")
                print("\n".join(plan.scalars().all()))
                await savepoint.rollback()

            assert await family_state(session, family_id) == before
    finally:
        await database.engine.dispose()
