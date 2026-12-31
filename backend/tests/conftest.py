"""Fixtures shared by all tests."""

import os
from collections.abc import AsyncIterator, Iterator
from pathlib import Path
from urllib.parse import parse_qs

import httpx2 as httpx
import pytest
from alembic import command
from alembic.config import Config
from cryptography.fernet import Fernet
from database_safety import require_separate_database
from dotenv import dotenv_values
from fake_answer_model import FakeAnswerModel
from fake_embedder import FakeEmbedder
from fake_github import FakeGitHub
from pydantic import SecretStr
from sqlalchemy.ext.asyncio import (
    AsyncConnection,
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
)
from temporary_schema import temporary_schema

from app.core.config import ENV_FILE, Settings
from app.core.database import create_engine, get_session
from app.main import create_app, create_github_login
from app.services.indexing import Indexer
from app.services.questions import QuestionService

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


@pytest.fixture
def github() -> FakeGitHub:
    return FakeGitHub()


@pytest.fixture
def api_settings(migrated_settings: Settings) -> Settings:
    """Return settings with GitHub login configured, using made-up credentials."""
    return migrated_settings.model_copy(
        update={
            "github_client_id": "test-client-id",
            "github_client_secret": SecretStr("test-client-secret"),
            "token_encryption_key": SecretStr(Fernet.generate_key().decode()),
        }
    )


@pytest.fixture
async def api(
    api_settings: Settings,
    github: FakeGitHub,
    embedder: FakeEmbedder,
    answer_model: FakeAnswerModel,
    db_session: AsyncSession,
) -> AsyncIterator[httpx.AsyncClient]:
    """Return a browser-like client for the API, connected to the fake GitHub."""
    app = create_app(api_settings)

    async def session_for_request() -> AsyncIterator[AsyncSession]:
        # Behave like a new session: forget objects and anything uncommitted.
        db_session.expunge_all()
        yield db_session
        await db_session.rollback()

    app.dependency_overrides[get_session] = session_for_request
    async with httpx.AsyncClient(transport=github.transport()) as github_http:
        app.state.github_login = create_github_login(api_settings, github_http)
        app.state.question_service = QuestionService(embedder, answer_model)
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://localhost"
        ) as client:
            yield client


@pytest.fixture
def embedder() -> FakeEmbedder:
    return FakeEmbedder()


@pytest.fixture
def answer_model() -> FakeAnswerModel:
    return FakeAnswerModel()


@pytest.fixture
async def indexer(
    api_settings: Settings,
    github: FakeGitHub,
    embedder: FakeEmbedder,
    db_connection: AsyncConnection,
) -> AsyncIterator[Indexer]:
    """Return an indexer that shares the test's transaction and fake GitHub."""
    sessions = async_sessionmaker(
        db_connection,
        expire_on_commit=False,
        join_transaction_mode="create_savepoint",
    )
    async with httpx.AsyncClient(transport=github.transport()) as http:
        login = create_github_login(api_settings, http)
        yield Indexer(sessions, login.client, login.cipher, embedder)


async def sign_in(api: httpx.AsyncClient, github: FakeGitHub) -> httpx.Response:
    """Go through the whole login as a browser would."""
    redirect = await api.get("/auth/github/login")
    query = redirect.headers["location"].partition("?")[2]
    sent = {name: values[0] for name, values in parse_qs(query).items()}
    code = github.approve(sent["code_challenge"])
    return await api.get(
        "/auth/github/callback", params={"code": code, "state": sent["state"]}
    )
