from collections.abc import AsyncIterator
from pathlib import Path

import httpx2
import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from tests.database import create_test_database, isolated_session
from tests.fake_calendar import FakeCalendar
from tests.fake_google import FakeGoogle
from tests.fake_parser import FakeParser
from tests.settings import make_settings
from tests.signin import client_for

BACKEND_DIR = Path(__file__).resolve().parents[1]


def alembic_config(database_url: str) -> Config:
    config = Config(BACKEND_DIR / "alembic.ini")
    config.attributes["database_url"] = database_url
    return config


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture(scope="session")
def database_url() -> str:
    """The test database, created and migrated to the latest schema."""
    url = create_test_database()
    command.upgrade(alembic_config(url), "head")
    return url


@pytest.fixture
async def db_session(database_url: str) -> AsyncIterator[AsyncSession]:
    async with isolated_session(database_url) as session:
        yield session


@pytest.fixture
def settings() -> Settings:
    return make_settings()


@pytest.fixture
def google(settings: Settings) -> FakeGoogle:
    return FakeGoogle(settings.google_client_id)


@pytest.fixture
def fake_parser() -> FakeParser:
    return FakeParser()


@pytest.fixture
def fake_calendar() -> FakeCalendar:
    return FakeCalendar()


@pytest.fixture
async def client(
    settings: Settings,
    google: FakeGoogle,
    db_session: AsyncSession,
    fake_parser: FakeParser,
    fake_calendar: FakeCalendar,
) -> AsyncIterator[httpx2.AsyncClient]:
    async with client_for(
        settings, google, db_session, fake_parser, calendar=fake_calendar
    ) as client:
        yield client
