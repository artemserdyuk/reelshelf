from collections.abc import AsyncGenerator
from typing import Annotated, cast

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from reelshelf.bootstrap import Container
from reelshelf.db.session import Database
from reelshelf.domain.entities import User
from reelshelf.domain.errors import UnauthorizedError
from reelshelf.services.auth import AuthService
from reelshelf.services.entries import EntryService

bearer_scheme = HTTPBearer(auto_error=False)


async def get_container(request: Request) -> Container:
    # Reuse the container created by create_app().
    return cast(Container, request.app.state.container)


async def get_db_session(request: Request) -> AsyncGenerator[AsyncSession]:
    database = cast(Database, request.app.state.database)

    async with database.sessions() as session:
        yield session


async def get_auth_service(
    container: Annotated[Container, Depends(get_container)],
) -> AuthService:
    return AuthService(
        users=container.users,
        password_hasher=container.password_hasher,
        tokens=container.tokens,
        refresh_tokens=container.refresh_tokens,
        sessions=container.refresh_sessions,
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
    container: Annotated[Container, Depends(get_container)],
) -> EntryService:
    return EntryService(
        entries=container.entries,
    )
