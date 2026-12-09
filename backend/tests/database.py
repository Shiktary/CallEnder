"""Test database support.

Tests use their own database, named after the development one with a `_test` suffix (the
browser test uses `_e2e`), on the PostgreSQL server from Docker Compose.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import psycopg
from psycopg import sql
from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL, NullPool
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.config import ENV_FILE


class ServerSettings(BaseSettings):
    model_config = SettingsConfigDict(env_ignore_empty=True, extra="ignore")

    postgres_user: str
    postgres_password: SecretStr
    postgres_db: str


def create_test_database(suffix: str = "_test", fresh: bool = False) -> str:
    """Create the test database if needed and return its SQLAlchemy URL.

    `fresh` drops it first, for a run that must start empty.
    """
    server = ServerSettings(_env_file=ENV_FILE)
    name = f"{server.postgres_db}{suffix}"
    password = server.postgres_password.get_secret_value()

    with psycopg.connect(
        host="localhost",
        port=5432,
        user=server.postgres_user,
        password=password,
        dbname=server.postgres_db,
        autocommit=True,
        connect_timeout=5,
    ) as connection:
        if fresh:
            connection.execute(
                sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name))
            )
        exists = connection.execute("SELECT 1 FROM pg_database WHERE datname = %s", [name])
        if exists.fetchone() is None:
            connection.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))

    url = URL.create(
        "postgresql+psycopg",
        username=server.postgres_user,
        password=password,
        host="localhost",
        port=5432,
        database=name,
    )
    return url.render_as_string(hide_password=False)


@asynccontextmanager
async def isolated_session(url: str) -> AsyncIterator[AsyncSession]:
    """A session whose changes, including commits, are rolled back on exit."""
    engine = create_async_engine(url, poolclass=NullPool)
    try:
        async with engine.connect() as connection:
            transaction = await connection.begin()
            # expire_on_commit matches the application's sessions.
            async with AsyncSession(
                bind=connection,
                join_transaction_mode="create_savepoint",
                expire_on_commit=False,
            ) as session:
                yield session
            await transaction.rollback()
    finally:
        await engine.dispose()
