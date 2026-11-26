from datetime import UTC, datetime
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from reelshelf.domain.entities import EntryStatus, WatchlistEntry
from reelshelf.domain.errors import BusinessRuleError
from reelshelf.domain.repositories import EntryRepository
from reelshelf.services.entries import EntryService

pytestmark = pytest.mark.unit


async def test_planned_entry_cannot_be_rated() -> None:
    now = datetime.now(UTC)
    entry = WatchlistEntry(
        id=uuid4(),
        user_id=uuid4(),
        title="Arrival",
        status=EntryStatus.PLANNED,
        created_at=now,
        updated_at=now,
    )

    # Model the repository response without opening a database connection.
    repository = AsyncMock(spec=EntryRepository)
    repository.get_for_user.return_value = entry
    service = EntryService(entries=repository)

    with pytest.raises(BusinessRuleError, match="Only watched entries"):
        await service.update(
            entry_id=entry.id,
            user_id=entry.user_id,
            changes={"rating": 9},
        )

    # Rejecting an invalid operation must have no write side effect.
    repository.update.assert_not_awaited()
