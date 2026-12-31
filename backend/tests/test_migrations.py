"""Tests that migrations apply, roll back and match the models."""

import asyncio

import pytest
from alembic import command
from conftest import make_alembic_config
from sqlalchemy import inspect
from temporary_schema import temporary_schema

from app.core.config import Settings
from app.core.database import create_engine
from app.models import Base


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


def test_migrations_apply_roll_back_and_apply_again(test_database_url: str) -> None:
    with temporary_schema(test_database_url) as url:
        settings = Settings(_env_file=None, app_env="test", database_url=url)
        config = make_alembic_config(settings)
        assert table_names(settings) == set()

        command.upgrade(config, "head")
        assert table_names(settings) == set(Base.metadata.tables)

        command.downgrade(config, "base")
        assert table_names(settings) == set()

        command.upgrade(config, "head")
        assert table_names(settings) == set(Base.metadata.tables)


def test_models_and_migrations_describe_the_same_schema(
    migrated_settings: Settings,
) -> None:
    # Raises if autogenerate would find anything left to migrate.
    command.check(make_alembic_config(migrated_settings))


def test_migrations_print_sql_without_connecting(
    capsys: pytest.CaptureFixture[str],
) -> None:
    settings = Settings(
        _env_file=None,
        app_env="test",
        database_url="postgresql+psycopg://unused:unused@127.0.0.1:1/unused",
    )

    command.upgrade(make_alembic_config(settings), "head", sql=True)

    assert "CREATE TABLE users" in capsys.readouterr().out
