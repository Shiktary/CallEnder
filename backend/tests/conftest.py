from collections.abc import AsyncIterator

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from tests.database import create_test_database, isolated_session


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture(scope="session")
def database_url() -> str:
    return create_test_database()


@pytest.fixture
async def db_session(database_url: str) -> AsyncIterator[AsyncSession]:
    async with isolated_session(database_url) as session:
        yield session
