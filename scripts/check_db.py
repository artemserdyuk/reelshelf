from typing import Annotated

from fastapi import Depends
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from reelshelf.api.dependencies import get_db_session
from reelshelf.main import create_app


def main() -> None:
    app = create_app()

    @app.get("/_check/db")
    async def check_db(
        session: Annotated[AsyncSession, Depends(get_db_session)],
    ) -> dict[str, int]:
        result = await session.execute(text("SELECT 1"))

        value = result.scalar_one()
        if value != 1:
            raise RuntimeError(f"Unexpected database response: {value!r}")
        return {"value": value}

    with TestClient(app) as client:
        response = client.get("/_check/db")
        response.raise_for_status()
        print(response.json())


if __name__ == "__main__":
    main()
