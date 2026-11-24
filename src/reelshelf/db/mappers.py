from reelshelf.db.models import RefreshSessionRow, UserRow, WatchlistEntryRow
from reelshelf.domain.entities import (
    EntryStatus,
    RefreshSession,
    User,
    WatchlistEntry,
)


def to_user(row: UserRow) -> User:
    return User(
        id=row.id,
        username=row.username,
        password_hash=row.password_hash,
        created_at=row.created_at,
    )


def to_entry(row: WatchlistEntryRow) -> WatchlistEntry:
    return WatchlistEntry(
        id=row.id,
        user_id=row.user_id,
        title=row.title,
        release_year=row.release_year,
        # В строке БД лежит "watched", а сервис ожидает EntryStatus.WATCHED.
        status=EntryStatus(row.status),
        rating=row.rating,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def to_refresh_session(row: RefreshSessionRow) -> RefreshSession:
    return RefreshSession(
        jti=row.jti,
        family_id=row.family_id,
        user_id=row.user_id,
        expires_at=row.expires_at,
        used_at=row.used_at,
        revoked_at=row.revoked_at,
    )
