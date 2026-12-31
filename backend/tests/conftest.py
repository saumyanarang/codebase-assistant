"""Fixtures shared by all tests."""

import os

import pytest
from database_safety import require_separate_database
from dotenv import dotenv_values

from app.core.config import ENV_FILE, Settings


@pytest.fixture(scope="session")
def test_database_url() -> str:
    """Return TEST_DATABASE_URL after checking that it is safe to use."""
    env_file = dotenv_values(ENV_FILE)
    test_url = os.environ.get("TEST_DATABASE_URL") or env_file.get("TEST_DATABASE_URL")
    # Check both places: a shell variable must not hide the URL in .env.
    app_urls = [os.environ.get("DATABASE_URL"), env_file.get("DATABASE_URL")]
    return require_separate_database(test_url, [url for url in app_urls if url])


@pytest.fixture
def database_settings(test_database_url: str) -> Settings:
    """Return settings that connect to the test database."""
    return Settings(_env_file=None, app_env="test", database_url=test_database_url)
