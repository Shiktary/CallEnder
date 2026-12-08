from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.config import Settings, load_settings
from app.db import create_engine
from app.routers import health


def create_app(settings: Settings | None = None) -> FastAPI:
    """Application factory. Run with `uvicorn app.main:create_app --factory`."""
    settings = settings or load_settings()
    # Creating the engine does not connect; connections open on first use.
    engine = create_engine(settings.database_url.get_secret_value())

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        await engine.dispose()

    app = FastAPI(title="Google Calendar Assistant", lifespan=lifespan)
    app.state.settings = settings
    app.state.session_factory = async_sessionmaker(engine, expire_on_commit=False)
    app.include_router(health.router)
    return app
