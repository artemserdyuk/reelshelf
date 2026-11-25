from collections.abc import AsyncIterator
from typing import Annotated, cast

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from reelshelf.bootstrap import Container
from reelshelf.db.session import Database
from reelshelf.domain.entities import User
from reelshelf.domain.errors import UnauthorizedError
from reelshelf.domain.repositories import (
    EntryRepository,
    RefreshSessionRepository,
    UserRepository,
)
from reelshelf.repositories.sql_entries import SqlEntryRepository
from reelshelf.repositories.sql_refresh_sessions import SqlRefreshSessionRepository
from reelshelf.repositories.sql_users import SqlUserRepository
from reelshelf.services.auth import AuthService
from reelshelf.services.entries import EntryService

bearer_scheme = HTTPBearer(auto_error=False)


async def get_container(request: Request) -> Container:
    # Reuse the container created by create_app().
    return cast(Container, request.app.state.container)


async def get_db_session(request: Request) -> AsyncIterator[AsyncSession]:
    database = cast(Database, request.app.state.database)

    # Begin one transaction. Commit on success and roll back on exception.
    async with database.sessions.begin() as session:
        yield session


DbSession = Annotated[
    AsyncSession,
    Depends(get_db_session, scope="function"),
]


async def get_user_repository(session: DbSession) -> UserRepository:
    return SqlUserRepository(session)


async def get_entry_repository(session: DbSession) -> EntryRepository:
    return SqlEntryRepository(session)


async def get_refresh_session_repository(
    session: DbSession,
) -> RefreshSessionRepository:
    return SqlRefreshSessionRepository(session)


async def get_auth_service(
    container: Annotated[Container, Depends(get_container)],
    users: Annotated[UserRepository, Depends(get_user_repository)],
    sessions: Annotated[
        RefreshSessionRepository,
        Depends(get_refresh_session_repository),
    ],
) -> AuthService:
    return AuthService(
        users=users,
        password_hasher=container.password_hasher,
        tokens=container.tokens,
        refresh_tokens=container.refresh_tokens,
        sessions=sessions,
        refresh_lifetime=container.refresh_lifetime,
    )


async def get_current_user(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None,
        Depends(bearer_scheme),
    ],
    service: Annotated[AuthService, Depends(get_auth_service)],
) -> User:
    if credentials is None:
        raise UnauthorizedError("Authentication required.")

    return await service.get_current_user(credentials.credentials)


async def get_entry_service(
    entries: Annotated[EntryRepository, Depends(get_entry_repository)],
) -> EntryService:
    return EntryService(entries=entries)
