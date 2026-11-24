from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    Uuid,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    """Base class for all database models."""


class UserRow(Base):
    __tablename__ = "users"

    __table_args__ = (
        CheckConstraint(
            "length(username) BETWEEN 3 AND 30",
            name="ck_users_username_length",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(), primary_key=True)
    username: Mapped[str] = mapped_column(String(30), unique=True)
    password_hash: Mapped[str] = mapped_column(Text())

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class WatchlistEntryRow(Base):
    __tablename__ = "watchlist_entries"

    __table_args__ = (
        CheckConstraint(
            "length(trim(title)) BETWEEN 1 AND 200",
            name="ck_entries_title_length",
        ),
        CheckConstraint(
            "release_year BETWEEN 1888 AND 2100",
            name="ck_entries_release_year",
        ),
        CheckConstraint(
            "status IN ('planned', 'watched')",
            name="ck_entries_status",
        ),
        CheckConstraint(
            "rating BETWEEN 1 AND 10",
            name="ck_entries_rating_range",
        ),
        CheckConstraint(
            "rating IS NULL OR status = 'watched'",
            name="ck_entries_rating_requires_watched",
        ),
        Index("ix_entries_owner_created_id", "user_id", "created_at", "id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(), primary_key=True)

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))

    title: Mapped[str] = mapped_column(String(200))
    release_year: Mapped[int | None] = mapped_column()

    status: Mapped[str] = mapped_column(String(7))
    rating: Mapped[int | None] = mapped_column()

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class RefreshSessionRow(Base):
    __tablename__ = "refresh_sessions"

    __table_args__ = (Index("ix_refresh_sessions_family_id", "family_id"),)

    jti: Mapped[UUID] = mapped_column(Uuid(), primary_key=True)
    family_id: Mapped[UUID] = mapped_column(Uuid())
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))

    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
