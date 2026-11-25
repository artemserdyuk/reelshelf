from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from reelshelf.db.mappers import to_user
from reelshelf.db.models import UserRow
from reelshelf.domain.entities import User
from reelshelf.domain.errors import ConflictError


class SqlUserRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_id(self, user_id: UUID) -> User | None:
        row = await self._session.get(UserRow, user_id)
        return None if row is None else to_user(row)

    async def get_by_username(self, username: str) -> User | None:
        # The request schema already normalized the username.
        statement = select(UserRow).where(UserRow.username == username)
        row = (await self._session.scalars(statement)).one_or_none()
        return None if row is None else to_user(row)

    async def add(self, user: User) -> None:
        statement = (
            insert(UserRow)
            .values(
                id=user.id,
                username=user.username,
                password_hash=user.password_hash,
                created_at=user.created_at,
            )
            .on_conflict_do_nothing()
            .returning(UserRow.id)
        )
        inserted_id = (await self._session.execute(statement)).scalar_one_or_none()

        if inserted_id is None:
            # Match the conflict semantics of the existing repository.
            if await self.get_by_id(user.id) is not None:
                raise ConflictError("User ID already exists.")
            raise ConflictError("Username is already taken.")
