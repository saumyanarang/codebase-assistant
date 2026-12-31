"""Tests for listing, connecting and protecting repositories."""

from datetime import UTC, datetime, timedelta

import httpx2 as httpx
import pytest
from conftest import sign_in
from factories import make_user
from fake_github import FakeGitHub
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Conversation, RepoAccess, Repository

pytestmark = pytest.mark.anyio


@pytest.fixture
async def signed_in(api: httpx.AsyncClient, github: FakeGitHub) -> httpx.AsyncClient:
    github.add_repository(11, "octocat/hello")
    await sign_in(api, github)
    return api


async def connect(api: httpx.AsyncClient, github_id: int = 11) -> dict:
    response = await api.post("/repositories", json={"github_id": github_id})
    assert response.status_code == 201
    return response.json()


async def make_access_check_due(session: AsyncSession) -> None:
    long_ago = datetime.now(UTC) - timedelta(days=1)
    await session.execute(update(RepoAccess).values(verified_at=long_ago))
    await session.commit()


async def count(session: AsyncSession, model: type) -> int:
    return await session.scalar(select(func.count()).select_from(model))


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/github/repositories"),
        ("GET", "/repositories"),
        ("POST", "/repositories"),
        ("GET", "/repositories/1"),
        ("DELETE", "/repositories/1"),
    ],
)
async def test_every_endpoint_requires_signing_in(
    api: httpx.AsyncClient, method: str, path: str
) -> None:
    body = {"github_id": 1} if method == "POST" else None
    assert (await api.request(method, path, json=body)).status_code == 401


async def test_list_shows_all_pages_and_what_is_connected(
    signed_in: httpx.AsyncClient, github: FakeGitHub
) -> None:
    for number in range(150):
        github.add_repository(1000 + number, f"octocat/extra-{number}")
    await connect(signed_in)

    items = (await signed_in.get("/github/repositories")).json()

    assert len(items) == 151
    assert [i["full_name"] for i in items if i["connected"]] == ["octocat/hello"]


async def test_connecting_twice_keeps_one_repository(
    signed_in: httpx.AsyncClient, github: FakeGitHub
) -> None:
    first = await connect(signed_in)
    github.repositories[11]["full_name"] = "octocat/renamed"
    second = await connect(signed_in)

    assert second == {**first, "full_name": "octocat/renamed"}
    assert (await signed_in.get("/repositories")).json() == [second]


async def test_a_repository_github_does_not_show_cannot_be_connected(
    signed_in: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    response = await signed_in.post("/repositories", json={"github_id": 404})

    assert response.status_code == 404
    assert await count(db_session, Repository) == 0


@pytest.mark.parametrize("github_id", [0, -1, 2**63, "octocat/hello"])
async def test_invalid_ids_are_rejected(
    signed_in: httpx.AsyncClient, github_id: object
) -> None:
    response = await signed_in.post("/repositories", json={"github_id": github_id})
    assert response.status_code == 422


async def test_other_users_cannot_see_or_disconnect_a_repository(
    signed_in: httpx.AsyncClient, github: FakeGitHub
) -> None:
    path = f"/repositories/{(await connect(signed_in))['id']}"
    github.user = {"id": 502, "login": "someone-else"}
    await sign_in(signed_in, github)

    assert (await signed_in.get("/repositories")).json() == []
    assert (await signed_in.get(path)).status_code == 404
    assert (await signed_in.delete(path)).status_code == 404


async def test_recent_access_is_trusted_without_asking_github(
    signed_in: httpx.AsyncClient, github: FakeGitHub
) -> None:
    path = f"/repositories/{(await connect(signed_in))['id']}"
    github.requests.clear()

    assert (await signed_in.get(path)).status_code == 200
    assert github.requests == []


async def test_old_access_is_checked_again(
    signed_in: httpx.AsyncClient, github: FakeGitHub, db_session: AsyncSession
) -> None:
    path = f"/repositories/{(await connect(signed_in))['id']}"
    await make_access_check_due(db_session)
    github.requests.clear()

    assert (await signed_in.get(path)).status_code == 200
    assert (await signed_in.get(path)).status_code == 200
    assert github.requests == ["/repositories/11"]


async def test_access_withdrawn_on_github_is_withdrawn_here(
    signed_in: httpx.AsyncClient, github: FakeGitHub, db_session: AsyncSession
) -> None:
    path = f"/repositories/{(await connect(signed_in))['id']}"
    await make_access_check_due(db_session)
    del github.repositories[11]

    assert (await signed_in.get(path)).status_code == 404
    assert (await signed_in.get("/repositories")).json() == []


@pytest.mark.parametrize("failure", [403, 429, 500])
async def test_nothing_is_shown_while_access_cannot_be_checked(
    signed_in: httpx.AsyncClient,
    github: FakeGitHub,
    db_session: AsyncSession,
    failure: int,
) -> None:
    path = f"/repositories/{(await connect(signed_in))['id']}"
    await make_access_check_due(db_session)
    github.failure = failure

    assert (await signed_in.get(path)).status_code == 502
    # A temporary failure must not remove the access.
    github.failure = None
    assert (await signed_in.get(path)).status_code == 200


async def test_disconnecting_the_last_user_deletes_the_repository(
    signed_in: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    path = f"/repositories/{(await connect(signed_in))['id']}"

    assert (await signed_in.delete(path)).status_code == 204
    assert (await signed_in.get(path)).status_code == 404
    assert await count(db_session, Repository) == 0


async def test_disconnecting_leaves_other_users_alone(
    signed_in: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    repository_id = (await connect(signed_in))["id"]
    my_id = (await signed_in.get("/auth/me")).json()["id"]
    other = make_user(github_id=999)
    db_session.add(other)
    await db_session.flush()
    other_id = other.id
    db_session.add(RepoAccess(user_id=other_id, repository_id=repository_id))
    for user_id in (my_id, other_id):
        db_session.add(
            Conversation(user_id=user_id, repository_id=repository_id, title="t")
        )
    await db_session.commit()

    assert (await signed_in.delete(f"/repositories/{repository_id}")).status_code == 204

    assert await count(db_session, Repository) == 1
    owners = await db_session.scalars(select(Conversation.user_id))
    assert owners.all() == [other_id]
