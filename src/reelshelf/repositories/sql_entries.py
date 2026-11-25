from uuid import UUID

from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from reelshelf.db.mappers import to_entry
from reelshelf.db.models import WatchlistEntryRow
from reelshelf.domain.entities import (
    EntryPage,
    EntryStatus,
    EntrySummary,
    WatchlistEntry,
)
from reelshelf.domain.errors import ConflictError, NotFoundError


class SqlEntryRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, entry: WatchlistEntry) -> None:
        statement = (
            insert(WatchlistEntryRow)
            .values(
                id=entry.id,
                user_id=entry.user_id,
                title=entry.title,
                release_year=entry.release_year,
                status=entry.status.value,
                rating=entry.rating,
                created_at=entry.created_at,
                updated_at=entry.updated_at,
            )
            .on_conflict_do_nothing(index_elements=[WatchlistEntryRow.id])
            .returning(WatchlistEntryRow.id)
        )
        inserted_id = (await self._session.execute(statement)).scalar_one_or_none()
        if inserted_id is None:
            raise ConflictError("Entry ID already exists.")

    async def get_for_user(
        self, entry_id: UUID, user_id: UUID
    ) -> WatchlistEntry | None:
        statement = (
            select(WatchlistEntryRow)
            .where(
                WatchlistEntryRow.id == entry_id,
                WatchlistEntryRow.user_id == user_id,
            )
            # EntryService also uses this read before updating a complete entity.
            .with_for_update()
        )
        row = (await self._session.scalars(statement)).one_or_none()
        return None if row is None else to_entry(row)

    async def list_for_user(
        self,
        user_id: UUID,
        *,
        status: EntryStatus | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> EntryPage:
        if not 1 <= limit <= 100:
            raise ValueError("limit must be between 1 and 100.")
        if offset < 0:
            raise ValueError("offset must be non-negative.")

        filters = [WatchlistEntryRow.user_id == user_id]
        if status is not None:
            filters.append(WatchlistEntryRow.status == status.value)

        count_query = (
            select(func.count()).select_from(WatchlistEntryRow).where(*filters)
        )
        total = (await self._session.execute(count_query)).scalar_one()

        page_query = (
            select(WatchlistEntryRow)
            .where(*filters)
            .order_by(WatchlistEntryRow.created_at.desc(), WatchlistEntryRow.id.desc())
            .limit(limit)
            .offset(offset)
        )
        rows = (await self._session.scalars(page_query)).all()
        return EntryPage(items=tuple(to_entry(row) for row in rows), total=total)

    async def update(self, entry: WatchlistEntry) -> None:
        statement = (
            update(WatchlistEntryRow)
            .where(
                WatchlistEntryRow.id == entry.id,
                WatchlistEntryRow.user_id == entry.user_id,
            )
            .values(
                title=entry.title,
                release_year=entry.release_year,
                status=entry.status.value,
                rating=entry.rating,
                updated_at=entry.updated_at,
            )
            .returning(WatchlistEntryRow.id)
        )
        updated_id = (await self._session.execute(statement)).scalar_one_or_none()
        if updated_id is None:
            raise NotFoundError("Watchlist entry not found.")

    async def delete_for_user(self, entry_id: UUID, user_id: UUID) -> bool:
        statement = (
            delete(WatchlistEntryRow)
            .where(
                WatchlistEntryRow.id == entry_id,
                WatchlistEntryRow.user_id == user_id,
            )
            .returning(WatchlistEntryRow.id)
        )
        deleted_id = (await self._session.execute(statement)).scalar_one_or_none()
        return deleted_id is not None

    async def summary_for_user(self, user_id: UUID) -> EntrySummary:
        statement = select(
            func.count(),
            func.count().filter(WatchlistEntryRow.status == EntryStatus.PLANNED.value),
            func.count().filter(WatchlistEntryRow.status == EntryStatus.WATCHED.value),
            func.avg(WatchlistEntryRow.rating),
        ).where(WatchlistEntryRow.user_id == user_id)

        total, planned, watched, average = (
            await self._session.execute(statement)
        ).one()
        return EntrySummary(
            total=total,
            planned=planned,
            watched=watched,
            average_rating=None if average is None else float(average),
        )
