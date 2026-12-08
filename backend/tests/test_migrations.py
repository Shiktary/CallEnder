from pathlib import Path

import psycopg
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory

BACKEND_DIR = Path(__file__).resolve().parents[1]


def alembic_config(database_url: str) -> Config:
    config = Config(BACKEND_DIR / "alembic.ini")
    config.attributes["database_url"] = database_url
    return config


def applied_revisions(database_url: str) -> list[str]:
    plain_url = database_url.replace("postgresql+psycopg://", "postgresql://")
    with psycopg.connect(plain_url) as connection:
        rows = connection.execute("SELECT version_num FROM alembic_version").fetchall()
    return [row[0] for row in rows]


def test_migrations_upgrade_downgrade_and_upgrade_again(database_url: str) -> None:
    config = alembic_config(database_url)
    head = ScriptDirectory.from_config(config).get_current_head()

    command.upgrade(config, "head")
    assert applied_revisions(database_url) == [head]

    command.downgrade(config, "base")
    assert applied_revisions(database_url) == []

    command.upgrade(config, "head")
    assert applied_revisions(database_url) == [head]


def test_models_and_migrations_agree(database_url: str) -> None:
    config = alembic_config(database_url)
    command.upgrade(config, "head")

    # Raises if the models declare changes that no migration makes.
    command.check(config)
