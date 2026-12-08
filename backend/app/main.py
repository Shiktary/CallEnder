from fastapi import FastAPI

from app.config import Settings, load_settings
from app.routers import health


def create_app(settings: Settings | None = None) -> FastAPI:
    """Application factory. Run with `uvicorn app.main:create_app --factory`."""
    app = FastAPI(title="Google Calendar Assistant")
    app.state.settings = settings or load_settings()
    app.include_router(health.router)
    return app
