"""Tests for signing in with GitHub, sessions and token storage."""

from datetime import UTC, datetime, timedelta

import httpx2 as httpx
import pytest
from conftest import sign_in
from fake_github import FakeGitHub
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.main import create_app
from app.models import GitHubToken, User, UserSession

pytestmark = pytest.mark.anyio


async def test_signing_in_creates_a_user_and_a_session(
    api: httpx.AsyncClient, github: FakeGitHub
) -> None:
    assert (await api.get("/auth/me")).status_code == 401

    response = await sign_in(api, github)
    me = await api.get("/auth/me")

    assert response.status_code == 302
    assert response.headers["location"] == "/auth/me"
    assert me.json()["github_login"] == "octocat"
    assert set(me.json()) == {"id", "github_login"}


async def test_cookies_are_hidden_from_scripts_and_other_sites(
    api: httpx.AsyncClient, github: FakeGitHub
) -> None:
    login = await api.get("/auth/github/login")
    callback = await sign_in(api, github)

    for response, name in [(login, "github_login="), (callback, "session=")]:
        cookies = response.headers.get_list("set-cookie")
        cookie = next(c for c in cookies if c.startswith(name))
        assert "HttpOnly" in cookie
        assert "SameSite=lax" in cookie


async def test_production_cookies_require_https(api_settings: Settings) -> None:
    settings = api_settings.model_copy(update={"app_env": "production"})
    with TestClient(create_app(settings), follow_redirects=False) as client:
        cookie = client.get("/auth/github/login").headers["set-cookie"]

    assert "Secure" in cookie


async def test_a_second_login_updates_the_same_user(
    api: httpx.AsyncClient, github: FakeGitHub, db_session: AsyncSession
) -> None:
    await sign_in(api, github)
    first = (await api.get("/auth/me")).json()
    github.user["login"] = "renamed"
    await sign_in(api, github)
    second = (await api.get("/auth/me")).json()

    assert second == {"id": first["id"], "github_login": "renamed"}
    assert await db_session.scalar(select(func.count()).select_from(User)) == 1


@pytest.mark.parametrize("state", ["", "wrong", "wröng"])
async def test_callback_with_the_wrong_state_is_rejected(
    api: httpx.AsyncClient, github: FakeGitHub, state: str
) -> None:
    await api.get("/auth/github/login")
    response = await api.get(
        "/auth/github/callback", params={"code": "code", "state": state}
    )

    assert response.status_code == 400
    assert github.requests == []


async def test_callback_that_this_browser_did_not_start_is_rejected(
    api: httpx.AsyncClient, github: FakeGitHub
) -> None:
    for state in ("", "any"):
        response = await api.get(
            "/auth/github/callback", params={"code": "code", "state": state}
        )
        assert response.status_code == 400
    assert github.requests == []


async def test_login_fails_if_the_code_belongs_to_another_login(
    api: httpx.AsyncClient, github: FakeGitHub
) -> None:
    stolen_code = github.approve("challenge of another browser")
    await api.get("/auth/github/login")
    state = api.cookies["github_login"].partition(".")[0]

    response = await api.get(
        "/auth/github/callback", params={"code": stolen_code, "state": state}
    )

    assert response.status_code == 401
    assert (await api.get("/auth/me")).status_code == 401


async def test_stored_tokens_and_sessions_are_not_readable(
    api: httpx.AsyncClient, github: FakeGitHub, db_session: AsyncSession
) -> None:
    await sign_in(api, github)
    token = await db_session.scalar(select(GitHubToken))
    stored = await db_session.scalar(select(UserSession))

    assert "access-1" not in token.access_token_encrypted
    assert "refresh-1" not in token.refresh_token_encrypted
    assert stored.token_hash != api.cookies["session"]


async def test_logging_out_ends_the_session_on_the_server(
    api: httpx.AsyncClient, github: FakeGitHub
) -> None:
    await sign_in(api, github)
    copied_cookie = api.cookies["session"]

    assert (await api.post("/auth/logout")).status_code == 204
    assert "session" not in api.cookies
    api.cookies.set("session", copied_cookie)
    assert (await api.get("/auth/me")).status_code == 401
    assert (await api.post("/auth/logout")).status_code == 204


async def test_expired_sessions_do_not_work(
    api: httpx.AsyncClient, github: FakeGitHub, db_session: AsyncSession
) -> None:
    await sign_in(api, github)
    await db_session.execute(
        update(UserSession).values(expires_at=datetime.now(UTC) - timedelta(hours=1))
    )
    await db_session.commit()

    assert (await api.get("/auth/me")).status_code == 401


async def test_expired_github_token_is_renewed_and_saved(
    api: httpx.AsyncClient, github: FakeGitHub
) -> None:
    github.token_lifetime = 60  # Inside the margin, so it is renewed at once.
    await sign_in(api, github)
    github.token_lifetime = 28800

    # The fake accepts only the newest tokens, so both need the renewed ones.
    for _ in range(2):
        assert (await api.get("/github/repositories")).status_code == 200
    assert github.requests.count("/login/oauth/access_token") == 2


async def test_user_must_sign_in_again_when_github_rejects_the_renewal(
    api: httpx.AsyncClient, github: FakeGitHub
) -> None:
    github.token_lifetime = 60
    await sign_in(api, github)
    github._refresh_token = "replaced elsewhere"

    response = await api.get("/github/repositories")

    assert response.status_code == 401
    assert "Sign in again" in response.json()["detail"]


async def test_login_answers_503_until_it_is_configured(
    database_settings: Settings,
) -> None:
    with TestClient(create_app(database_settings)) as client:
        response = client.get("/auth/github/login")

    assert response.status_code == 503
    assert response.json() == {"detail": "GitHub login is not configured"}
