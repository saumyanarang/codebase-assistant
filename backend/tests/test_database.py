"""Tests for the engine, per-request sessions and the readiness endpoint."""

from pathlib import Path

import certifi
import pytest
from database_safety import require_separate_database
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.database import SessionDep, _certificate_options, ping
from app.main import create_app

APP_URL = "postgresql+psycopg://user:hidden-password@db.example.com/app"


def test_ready_when_database_responds(database_settings: Settings) -> None:
    with TestClient(create_app(database_settings)) as client:
        response = client.get("/health/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_connects_when_the_certificate_file_is_from_another_system(
    database_settings: Settings, test_database_url: str
) -> None:
    url = make_url(test_database_url).update_query_dict(
        {"sslmode": "verify-full", "sslrootcert": "/missing/cert.pem"}
    )
    secret = SecretStr(url.render_as_string(hide_password=False))
    settings = database_settings.model_copy(update={"database_url": secret})

    with TestClient(create_app(settings)) as client:
        assert client.get("/health/ready").status_code == 200


def test_only_a_missing_certificate_file_is_replaced(tmp_path: Path) -> None:
    existing = tmp_path / "cert.pem"
    existing.touch()

    def options(query: str) -> dict[str, str]:
        return _certificate_options(make_url(f"{APP_URL}?sslmode=verify-full{query}"))

    assert options("&sslrootcert=/missing.pem") == {"sslrootcert": certifi.where()}
    assert options(f"&sslrootcert={existing}") == {}
    assert options("&sslrootcert=system") == {}
    assert options("") == {}


def test_unreachable_database_gives_503_without_leaking_details(
    caplog: pytest.LogCaptureFixture,
) -> None:
    # Nothing listens on port 1, so the connection is refused immediately.
    settings = Settings(
        _env_file=None,
        app_env="test",
        database_url="postgresql+psycopg://hidden-user:hidden-password@127.0.0.1:1/x",
    )
    with TestClient(create_app(settings)) as client:
        ready = client.get("/health/ready")
        health = client.get("/health")

    assert ready.status_code == 503
    assert ready.json() == {"status": "unavailable"}
    assert "Database readiness check failed" in caplog.text
    for secret in ("hidden-user", "hidden-password", "127.0.0.1"):
        assert secret not in caplog.text
    # The process itself is still healthy.
    assert health.status_code == 200


def test_each_request_gets_its_own_session_from_one_engine(
    database_settings: Settings, test_database_url: str
) -> None:
    app = create_app(database_settings)
    sessions: list[AsyncSession] = []

    @app.get("/use-session")
    async def use_session(session: SessionDep) -> None:
        await ping(session)
        sessions.append(session)

    with TestClient(app) as client:
        client.get("/use-session")
        client.get("/use-session")

        first, second = sessions
        assert first is not second
        assert first.bind is second.bind is app.state.engine
        used, expected = app.state.engine.url, make_url(test_database_url)
        assert (used.host, used.database) == (expected.host, expected.database)


@pytest.mark.parametrize("fails", [False, True])
def test_session_is_closed_after_the_request(
    database_settings: Settings, fails: bool
) -> None:
    app = create_app(database_settings)
    sessions: list[AsyncSession] = []

    @app.get("/use-session")
    async def use_session(session: SessionDep) -> None:
        await ping(session)
        assert app.state.engine.pool.checkedout() == 1
        sessions.append(session)
        if fails:
            raise RuntimeError("request failed")

    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get("/use-session")

        assert response.status_code == (500 if fails else 200)
        assert not sessions[0].in_transaction()
        assert app.state.engine.pool.checkedout() == 0


def test_shutdown_closes_pooled_connections(database_settings: Settings) -> None:
    app = create_app(database_settings)
    with TestClient(app) as client:
        client.get("/health/ready")
        pool = app.state.engine.pool
        assert pool.checkedin() == 1

    assert pool.checkedin() == 0


@pytest.mark.parametrize(
    "test_url",
    [
        APP_URL,
        # Different credentials, port spelling and options, but the same database.
        "postgresql+psycopg://other:pw@DB.example.com:5432/app?sslmode=require",
    ],
)
def test_guard_refuses_the_application_database(test_url: str) -> None:
    with pytest.raises(RuntimeError, match="same database") as error:
        require_separate_database(test_url, [APP_URL])

    assert "hidden-password" not in str(error.value)


def test_guard_treats_neon_pooled_and_direct_hosts_as_the_same_database() -> None:
    direct = "postgresql+psycopg://u:p@ep-name-123.region.example.com/app"
    pooled = "postgresql+psycopg://u:p@ep-name-123-pooler.region.example.com/app"

    with pytest.raises(RuntimeError, match="same database"):
        require_separate_database(pooled, [direct])


@pytest.mark.parametrize("missing", [None, ""])
def test_guard_requires_a_test_url(missing: str | None) -> None:
    with pytest.raises(RuntimeError, match="not set"):
        require_separate_database(missing, [APP_URL])


def test_guard_accepts_a_separate_database() -> None:
    test_url = APP_URL + "_test"

    assert require_separate_database(test_url, [APP_URL]) == test_url
