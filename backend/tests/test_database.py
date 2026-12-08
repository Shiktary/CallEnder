from typing import Annotated

import pytest
from fastapi import Depends
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.db import get_session
from app.main import create_app
from tests.database import isolated_session

pytestmark = pytest.mark.anyio


async def test_tests_run_against_a_separate_database(db_session: AsyncSession) -> None:
    name = await db_session.scalar(text("SELECT current_database()"))

    assert name is not None
    assert name.endswith("_test")


async def test_committed_changes_do_not_outlive_the_test(database_url: str) -> None:
    async with isolated_session(database_url) as first:
        await first.execute(text("CREATE TABLE leak_probe (id int)"))
        await first.commit()
        assert await first.scalar(text("SELECT to_regclass('leak_probe')")) is not None

    async with isolated_session(database_url) as second:
        assert await second.scalar(text("SELECT to_regclass('leak_probe')")) is None


def test_requests_get_a_working_session(database_url: str) -> None:
    settings = Settings(database_url=SecretStr(database_url), app_origin="http://localhost:3000")
    app = create_app(settings)

    @app.get("/probe")
    async def probe(session: Annotated[AsyncSession, Depends(get_session)]) -> int | None:
        value: int | None = await session.scalar(text("SELECT 1"))
        return value

    with TestClient(app) as client:
        assert client.get("/probe").json() == 1
