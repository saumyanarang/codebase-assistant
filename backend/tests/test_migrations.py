"""Tests that migrations apply, roll back and match the models."""

import asyncio

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect

from app.core.config import Settings
from app.core.database import create_engine

TABLES = {"users", "repositories", "repo_access"}


def table_names(settings: Settings) -> set[str]:
    """Return the tables that exist, except Alembic's own version table."""

    async def query() -> set[str]:
        engine = create_engine(settings)
        try:
            async with engine.connect() as connection:
                names = await connection.run_sync(
                    lambda sync_connection: inspect(sync_connection).get_table_names()
                )
        finally:
            await engine.dispose()
        return set(names) - {"alembic_version"}

    return asyncio.run(query())


def test_migrations_apply_roll_back_and_apply_again(
    alembic_config: Config, database_settings: Settings
) -> None:
    command.downgrade(alembic_config, "base")
    assert table_names(database_settings) == set()

    command.upgrade(alembic_config, "head")
    assert table_names(database_settings) == TABLES

    command.downgrade(alembic_config, "base")
    assert table_names(database_settings) == set()

    command.upgrade(alembic_config, "head")
    assert table_names(database_settings) == TABLES


def test_models_and_migrations_describe_the_same_schema(
    migrated_database: None, alembic_config: Config
) -> None:
    # Raises if autogenerate would find anything left to migrate.
    command.check(alembic_config)
