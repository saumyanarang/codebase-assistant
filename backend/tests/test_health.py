"""Tests for the application and its health endpoint."""

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


def make_client(app_env: str) -> TestClient:
    """Build a client whose settings do not depend on the developer's .env.

    The database URL is a placeholder: these tests never connect to it.
    """
    settings = Settings(
        _env_file=None,
        app_env=app_env,
        allowed_github_ids={1},
        database_url="postgresql+psycopg://unused:unused@localhost/unused",
    )
    return TestClient(create_app(settings))


def test_health_returns_only_ok_status() -> None:
    response = make_client("test").get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.parametrize("path", ["/docs", "/redoc", "/openapi.json"])
def test_docs_are_hidden_only_in_production(path: str) -> None:
    assert make_client("development").get(path).status_code == 200
    assert make_client("production").get(path).status_code == 404
