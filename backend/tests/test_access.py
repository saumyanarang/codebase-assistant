"""Tests that the server itself decides who may do what.

These call the API directly, as an attacker would, without the frontend.
"""

import re
from datetime import timedelta

import httpx2 as httpx
import pytest
from conftest import sign_in
from fake_answer_model import FakeAnswerModel
from fake_github import FakeGitHub
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.main import create_app
from app.models import GitHubToken, Message, User
from app.services.indexing import Indexer

pytestmark = pytest.mark.anyio

# Everything a visitor may call without signing in. A new endpoint is private unless
# someone adds it here on purpose.
PUBLIC = {
    ("GET", "/health"),
    ("GET", "/health/ready"),
    ("GET", "/auth/github/login"),
    ("GET", "/auth/github/callback"),
    ("POST", "/auth/logout"),
    ("POST", "/demo/questions"),
}


def endpoints(settings: Settings) -> list[tuple[str, str]]:
    return [
        (method.upper(), path)
        for path, methods in create_app(settings).openapi()["paths"].items()
        for method in methods
    ]


async def call_private_endpoints(
    api: httpx.AsyncClient, settings: Settings
) -> dict[tuple[str, str], int]:
    """Call every endpoint that is not public, with valid input."""
    body = {"github_id": 11, "question": "How?"}
    return {
        (method, path): (
            await api.request(
                method,
                re.sub(r"{\w+}", "1", path),
                json=body if method == "POST" else None,
            )
        ).status_code
        for method, path in endpoints(settings)
        if (method, path) not in PUBLIC
    }


@pytest.fixture
async def url(api: httpx.AsyncClient, github: FakeGitHub, indexer: Indexer) -> str:
    """Connect and index a repository, and return its URL."""
    github.add_repository(11, "octocat/hello", private=False)
    github.files = {"a.py": "def check_password():\n    pass\n"}
    await sign_in(api, github)
    created = (await api.post("/repositories", json={"github_id": 11})).json()
    path = f"/repositories/{created['id']}"
    await api.post(f"{path}/index")
    await indexer.run_next()
    return path


async def test_every_private_endpoint_needs_a_login(
    api: httpx.AsyncClient, api_settings: Settings, answer_model: FakeAnswerModel
) -> None:
    results = await call_private_endpoints(api, api_settings)

    assert len(results) >= 12
    assert set(results.values()) == {401}, results
    assert answer_model.calls == []


async def test_only_invited_accounts_can_sign_in(
    api: httpx.AsyncClient,
    api_settings: Settings,
    github: FakeGitHub,
    db_session: AsyncSession,
) -> None:
    api_settings.allowed_github_ids = frozenset({999})
    api_settings.login_redirect_url = "https://frontend.example/app"

    refused = await sign_in(api, github)

    assert refused.headers["location"] == "https://frontend.example/?reason=not-invited"
    assert "session" not in api.cookies
    for table in (User, GitHubToken):
        assert await db_session.scalar(select(func.count()).select_from(table)) == 0

    api_settings.allowed_github_ids = frozenset({999, 501})
    await sign_in(api, github)
    assert (await api.get("/auth/me")).status_code == 200


async def test_losing_the_invitation_ends_access_at_once(
    api: httpx.AsyncClient, api_settings: Settings, url: str
) -> None:
    assert (await api.get(url)).status_code == 200
    api_settings.allowed_github_ids = frozenset({999})
    results = await call_private_endpoints(api, api_settings)
    assert set(results.values()) == {401}, results


async def test_questions_are_limited_per_day(
    api: httpx.AsyncClient,
    api_settings: Settings,
    url: str,
    answer_model: FakeAnswerModel,
    db_session: AsyncSession,
) -> None:
    api_settings.daily_question_limit = 2
    question = {"question": "check_password"}
    statuses = [
        (await api.post(f"{url}/questions", json=question)).status_code
        for _ in range(3)
    ]
    assert statuses == [200, 200, 429]
    assert len(answer_model.calls) == 2

    refused = await api.post(f"{url}/questions", json=question)
    assert 86_000 < int(refused.headers["retry-after"]) <= 86_400
    assert "daily limit" in refused.json()["detail"]

    # A day later they no longer count.
    await db_session.execute(
        update(Message).values(created_at=func.now() - timedelta(days=1, minutes=1))
    )
    await db_session.commit()
    assert (await api.post(f"{url}/questions", json=question)).status_code == 200


async def test_indexing_is_limited_per_day(
    api: httpx.AsyncClient, api_settings: Settings, url: str
) -> None:
    api_settings.daily_index_limit = 1
    refused = await api.post(f"{url}/index")
    assert refused.status_code == 429
    assert int(refused.headers["retry-after"]) > 0


async def test_no_response_may_be_cached(
    api: httpx.AsyncClient, github: FakeGitHub, url: str
) -> None:
    responses = [
        await api.get(url),
        await api.get("/repositories/999"),
        await api.get("/missing"),
        await api.get("/auth/github/login"),
        await api.post(f"{url}/questions", json={}),
        await sign_in(api, github),
    ]
    assert {r.status_code for r in responses} == {200, 302, 404, 422}
    for response in responses:
        assert response.headers["cache-control"] == "private, no-store"


def test_vercel_finds_a_ready_made_app(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://localhost/unused")
    monkeypatch.setenv("ALLOWED_GITHUB_IDS", "501")
    from server import app

    assert app.state.settings.may_sign_in(501)
    assert app.openapi_url is None
