from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import cast

from fastapi import FastAPI

from reelshelf.api.error_handlers import register_exception_handlers
from reelshelf.api.health import router as health_router
from reelshelf.api.request_logging import ReelShelfAPI
from reelshelf.api.v1.router import router as api_v1_router
from reelshelf.bootstrap import build_container
from reelshelf.core.config import Settings
from reelshelf.core.logging import configure_logging
from reelshelf.db.session import build_database


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
    settings = cast(Settings, app.state.settings)

    database = build_database(settings.database_url.get_secret_value())
    app.state.database = database

    try:
        yield
    finally:
        await database.engine.dispose()


def create_app(settings: Settings | None = None) -> FastAPI:
    resolved_settings: Settings = settings if settings is not None else Settings()
    configure_logging(resolved_settings.log_level)

    app = ReelShelfAPI(
        title=resolved_settings.app_name,
        version="0.1.0",
        description="A REST API for personal movie watchlists.",
        debug=False,
        lifespan=lifespan,
    )

    app.state.settings = resolved_settings

    # One container per app instance, shared by that app's requests.
    app.state.container = build_container(resolved_settings)

    register_exception_handlers(app)

    app.include_router(health_router)
    app.include_router(api_v1_router)
    return app
