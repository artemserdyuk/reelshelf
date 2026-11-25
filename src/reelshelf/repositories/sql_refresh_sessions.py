from datetime import datetime
from uuid import UUID

from sqlalchemy import select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from reelshelf.db.mappers import to_refresh_session
from reelshelf.db.models import RefreshSessionRow
from reelshelf.domain.entities import RefreshSession
from reelshelf.domain.errors import ConflictError


class SqlRefreshSessionRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def _lock_family(self, family_id: UUID) -> None:
        key = int.from_bytes(family_id.bytes[:8], byteorder="big", signed=True)
        await self._session.execute(
            text("SELECT pg_advisory_xact_lock(CAST(:key AS bigint))"),
            {"key": key},
        )

    async def _insert(self, session: RefreshSession) -> bool:
        statement = (
            insert(RefreshSessionRow)
            .values(
                jti=session.jti,
                family_id=session.family_id,
                user_id=session.user_id,
                expires_at=session.expires_at,
                used_at=session.used_at,
                revoked_at=session.revoked_at,
            )
            .on_conflict_do_nothing(index_elements=[RefreshSessionRow.jti])
            .returning(RefreshSessionRow.jti)
        )
        result = await self._session.execute(statement)
        return result.scalar_one_or_none() is not None

    async def add(self, session: RefreshSession) -> None:
        await self._lock_family(session.family_id)
        if not await self._insert(session):
            raise ConflictError("Refresh session already exists.")

    async def get_by_jti(self, jti: UUID) -> RefreshSession | None:
        row = await self._session.get(RefreshSessionRow, jti)
        return None if row is None else to_refresh_session(row)

    async def _get_locked(self, jti: UUID) -> RefreshSessionRow | None:
        # Read the immutable family ID before acquiring the family lock.
        query = select(RefreshSessionRow.family_id).where(RefreshSessionRow.jti == jti)
        family_id = (await self._session.execute(query)).scalar_one_or_none()
        if family_id is None:
            return None

        await self._lock_family(family_id)

        # Read the latest state after waiting for any previous transaction.
        return await self._session.get(RefreshSessionRow, jti, populate_existing=True)

    async def consume(self, jti: UUID, *, now: datetime) -> bool:
        row = await self._get_locked(jti)
        if (
            row is None
            or row.used_at is not None
            or row.revoked_at is not None
            or row.expires_at <= now
        ):
            return False

        row.used_at = now
        await self._session.flush()
        return True

    async def _revoke_locked(self, family_id: UUID, now: datetime) -> None:
        statement = (
            update(RefreshSessionRow)
            .where(
                RefreshSessionRow.family_id == family_id,
                RefreshSessionRow.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )
        await self._session.execute(statement)

    async def revoke_family(self, family_id: UUID, *, now: datetime) -> None:
        await self._lock_family(family_id)
        await self._revoke_locked(family_id, now)

    async def _active_for_action(
        self, jti: UUID, user_id: UUID, now: datetime
    ) -> RefreshSessionRow | None:
        row = await self._get_locked(jti)
        if (
            row is None
            or row.user_id != user_id
            or row.revoked_at is not None
            or row.expires_at <= now
        ):
            return None

        if row.used_at is not None:
            await self._revoke_locked(row.family_id, now)
            return None

        return row

    async def rotate(
        self,
        jti: UUID,
        *,
        user_id: UUID,
        new_jti: UUID,
        now: datetime,
    ) -> bool:
        row = await self._active_for_action(jti, user_id, now)
        if row is None:
            return False

        row.used_at = now
        await self._session.flush()

        successor = RefreshSession(
            jti=new_jti,
            family_id=row.family_id,
            user_id=row.user_id,
            expires_at=row.expires_at,
        )
        if not await self._insert(successor):
            # This is an internal failure. The transaction must roll back.
            raise RuntimeError("Generated refresh token ID already exists.")

        return True

    async def logout(self, jti: UUID, *, user_id: UUID, now: datetime) -> bool:
        row = await self._active_for_action(jti, user_id, now)
        if row is None:
            return False

        await self._revoke_locked(row.family_id, now)
        return True
