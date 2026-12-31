"""Tests for the rules the database enforces on users, repositories and access."""

from datetime import UTC, datetime

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import Base, RepoAccess, Repository, User

pytestmark = pytest.mark.anyio


def make_user(github_id: int = 1) -> User:
    return User(github_id=github_id, github_login="octocat")


def make_repository(github_id: int = 1) -> Repository:
    return Repository(
        github_id=github_id,
        full_name="octocat/hello",
        is_private=True,
        default_branch="main",
    )


async def save_access(session: AsyncSession) -> RepoAccess:
    """Save a user, a repository and the access between them."""
    access = RepoAccess(user=make_user(), repository=make_repository())
    session.add(access)
    await session.commit()
    return access


async def count(session: AsyncSession, model: type[Base]) -> int:
    return await session.scalar(select(func.count()).select_from(model))


async def test_access_links_a_user_to_a_repository(db_session: AsyncSession) -> None:
    access = await save_access(db_session)
    assert access.created_at.tzinfo is not None
    assert access.verified_at.tzinfo is not None
    # Forget the saved objects, so that the query really reads the database.
    db_session.expunge_all()

    user = await db_session.scalar(
        select(User).options(
            selectinload(User.repo_access).selectinload(RepoAccess.repository)
        )
    )

    assert [a.repository.full_name for a in user.repo_access] == ["octocat/hello"]


@pytest.mark.parametrize(
    ("make", "constraint"),
    [
        (make_user, "uq_users_github_id"),
        (make_repository, "uq_repositories_github_id"),
    ],
)
async def test_github_id_must_be_unique(
    db_session: AsyncSession, make, constraint: str
) -> None:
    db_session.add_all([make(github_id=7), make(github_id=7)])

    with pytest.raises(IntegrityError, match=constraint):
        await db_session.flush()


async def test_the_same_access_cannot_be_saved_twice(db_session: AsyncSession) -> None:
    access = await save_access(db_session)
    user_id, repository_id = access.user_id, access.repository_id
    db_session.expunge_all()
    db_session.add(RepoAccess(user_id=user_id, repository_id=repository_id))

    with pytest.raises(IntegrityError, match="pk_repo_access"):
        await db_session.flush()


@pytest.mark.parametrize("missing", ["user", "repository"])
async def test_access_needs_an_existing_user_and_repository(
    db_session: AsyncSession, missing: str
) -> None:
    user, repository = make_user(), make_repository()
    db_session.add_all([user, repository])
    await db_session.flush()
    # IDs start at 1, so no row ever has ID 0.
    ids = {"user_id": user.id, "repository_id": repository.id, f"{missing}_id": 0}
    db_session.add(RepoAccess(**ids))

    with pytest.raises(IntegrityError, match=f"fk_repo_access_{missing}_id"):
        await db_session.flush()


@pytest.mark.parametrize(("deleted", "kept"), [(User, Repository), (Repository, User)])
async def test_deleting_one_side_removes_access_but_keeps_the_other(
    db_session: AsyncSession, deleted: type[Base], kept: type[Base]
) -> None:
    await save_access(db_session)
    db_session.expunge_all()

    await db_session.delete(await db_session.scalar(select(deleted)))
    await db_session.commit()

    assert await count(db_session, deleted) == 0
    assert await count(db_session, RepoAccess) == 0
    assert await count(db_session, kept) == 1


async def test_updated_at_changes_when_a_row_is_updated(
    db_session: AsyncSession,
) -> None:
    long_ago = datetime(2020, 1, 1, tzinfo=UTC)
    user = make_user()
    user.created_at = user.updated_at = long_ago
    db_session.add(user)
    await db_session.commit()

    user.github_login = "renamed"
    await db_session.commit()

    assert user.updated_at > long_ago
    assert user.created_at == long_ago
