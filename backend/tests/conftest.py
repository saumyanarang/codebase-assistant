"""Fixtures shared by all tests."""

import os
from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from database_safety import require_separate_database
from dotenv import dotenv_values
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import ENV_FILE, Settings
from app.core.database import create_engine

ALEMBIC_INI = Path(__file__).resolve().parents[1] / "alembic.ini"


@pytest.fixture(scope="session")
def test_database_url() -> str:
    """Return TEST_DATABASE_URL after checking that it is safe to use."""
    env_file = dotenv_values(ENV_FILE)
    test_url = os.environ.get("TEST_DATABASE_URL") or env_file.get("TEST_DATABASE_URL")
    # Check both places: a shell variable must not hide the URL in .env.
    app_urls = [os.environ.get("DATABASE_URL"), env_file.get("DATABASE_URL")]
    return require_separate_database(test_url, [url for url in app_urls if url])


@pytest.fixture(scope="session")
def database_settings(test_database_url: str) -> Settings:
    """Return settings that connect to the test database."""
    return Settings(_env_file=None, app_env="test", database_url=test_database_url)


@pytest.fixture(scope="session")
def alembic_config(database_settings: Settings) -> Config:
    """Return an Alembic configuration that can only reach the test database."""
    config = Config(ALEMBIC_INI)
    config.attributes["settings"] = database_settings
    return config


@pytest.fixture(scope="session")
def migrated_database(alembic_config: Config) -> None:
    """Bring the test database up to the newest migration, once per test run."""
    command.upgrade(alembic_config, "head")


@pytest.fixture
def anyio_backend() -> str:
    """Run async tests on asyncio, as Uvicorn does."""
    return "asyncio"


@pytest.fixture
async def db_session(
    migrated_database: None, database_settings: Settings
) -> AsyncIterator[AsyncSession]:
    """Give a test a session whose changes are all undone afterwards.

    The test runs inside an outer transaction that is never committed. Commits
    made by the test only release a savepoint within it.
    """
    engine = create_engine(database_settings)
    try:
        async with engine.connect() as connection:
            transaction = await connection.begin()
            async with AsyncSession(
                connection,
                expire_on_commit=False,
                join_transaction_mode="create_savepoint",
            ) as session:
                yield session
            await transaction.rollback()
    finally:
        await engine.dispose()
