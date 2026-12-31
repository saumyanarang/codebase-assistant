"""Fixtures shared by all tests."""

import os
from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from database_safety import require_separate_database
from dotenv import dotenv_values
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine, AsyncSession
from temporary_schema import temporary_schema

from app.core.config import ENV_FILE, Settings
from app.core.database import create_engine

ALEMBIC_INI = Path(__file__).resolve().parents[1] / "alembic.ini"


def make_alembic_config(settings: Settings) -> Config:
    """Return an Alembic configuration that uses the given database."""
    config = Config(ALEMBIC_INI)
    config.attributes["settings"] = settings
    return config


@pytest.fixture(scope="session")
def test_database_url() -> str:
    """Return TEST_DATABASE_URL after checking that it is safe to use."""
    env_file = dotenv_values(ENV_FILE)
    test_url = os.environ.get("TEST_DATABASE_URL") or env_file.get("TEST_DATABASE_URL")
    # Check both places: a shell variable must not hide the URL in .env.
    app_urls = [os.environ.get("DATABASE_URL"), env_file.get("DATABASE_URL")]
    return require_separate_database(test_url, [url for url in app_urls if url])


@pytest.fixture(scope="session")
def database_settings(test_database_url: str) -> Iterator[Settings]:
    """Return settings for a private, empty schema in the test database."""
    with temporary_schema(test_database_url) as url:
        yield Settings(_env_file=None, app_env="test", database_url=url)


@pytest.fixture(scope="session")
def migrated_settings(database_settings: Settings) -> Settings:
    """Return settings for a schema that is on the newest migration."""
    command.upgrade(make_alembic_config(database_settings), "head")
    return database_settings


@pytest.fixture(scope="session")
def anyio_backend() -> str:
    """Run async tests on asyncio, as Uvicorn does."""
    return "asyncio"


@pytest.fixture(scope="session")
async def engine(
    migrated_settings: Settings, anyio_backend: str
) -> AsyncIterator[AsyncEngine]:
    """Return one engine for all async tests, because connecting is slow."""
    engine = create_engine(migrated_settings)
    yield engine
    await engine.dispose()


@pytest.fixture
async def db_connection(engine: AsyncEngine) -> AsyncIterator[AsyncConnection]:
    """Give a test a connection whose changes are all undone afterwards."""
    async with engine.connect() as connection:
        transaction = await connection.begin()
        yield connection
        await transaction.rollback()


@pytest.fixture
async def db_session(db_connection: AsyncConnection) -> AsyncIterator[AsyncSession]:
    """Give a test a session whose changes, even committed ones, are undone.

    Commits only release a savepoint inside the outer transaction, which is
    never committed.
    """
    async with AsyncSession(
        db_connection,
        expire_on_commit=False,
        join_transaction_mode="create_savepoint",
    ) as session:
        yield session
