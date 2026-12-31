"""Connecting repositories, and deciding who may see them."""

from datetime import UTC, datetime, timedelta

from pydantic import SecretStr
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import TokenCipher
from app.models import Conversation, RepoAccess, Repository
from app.services.accounts import get_access_token
from app.services.github import GitHubClient, GitHubNotFoundError, GitHubRepository

# How long to trust GitHub's last answer about a user's access.
ACCESS_CHECK_INTERVAL = timedelta(hours=1)


class RepositoryNotFoundError(Exception):
    """The repository does not exist or the user may not see it.

    The two cases are deliberately not told apart: saying "forbidden" would
    confirm that a private repository exists.
    """


async def connect_repository(
    session: AsyncSession,
    github: GitHubClient,
    token: SecretStr,
    user_id: int,
    github_id: int,
) -> Repository:
    """Record that the user may see a repository, after GitHub confirms it."""
    try:
        details = await github.get_repository(token, github_id)
    except GitHubNotFoundError:
        raise RepositoryNotFoundError from None
    repository = await _save_details(session, details)
    await session.execute(
        insert(RepoAccess)
        .values(user_id=user_id, repository_id=repository.id)
        .on_conflict_do_update(
            index_elements=[RepoAccess.user_id, RepoAccess.repository_id],
            set_={"verified_at": func.now()},
        )
    )
    await session.commit()
    return repository


async def list_connected(session: AsyncSession, user_id: int) -> list[Repository]:
    """Return the repositories the user has connected."""
    rows = await session.scalars(
        select(Repository)
        .join(RepoAccess, RepoAccess.repository_id == Repository.id)
        .where(RepoAccess.user_id == user_id)
        .order_by(func.lower(Repository.full_name))
    )
    return list(rows)


async def get_accessible(
    session: AsyncSession,
    cipher: TokenCipher,
    github: GitHubClient,
    user_id: int,
    repository_id: int,
) -> Repository:
    """Return a repository only if the user may see it now.

    Everything that reads a repository's contents must go through here. People
    lose access on GitHub without telling us, so an old answer is checked again.
    If GitHub cannot be asked, the error is raised and nothing is shown.
    """
    row = (
        await session.execute(
            select(Repository, RepoAccess.verified_at)
            .join(RepoAccess, RepoAccess.repository_id == Repository.id)
            .where(RepoAccess.user_id == user_id, Repository.id == repository_id)
        )
    ).one_or_none()
    if row is None:
        raise RepositoryNotFoundError
    repository, verified_at = row
    if verified_at > datetime.now(UTC) - ACCESS_CHECK_INTERVAL:
        return repository

    token = await get_access_token(session, cipher, github, user_id)
    try:
        return await connect_repository(
            session, github, token, user_id, repository.github_id
        )
    except RepositoryNotFoundError:
        await session.execute(
            delete(RepoAccess).where(
                RepoAccess.user_id == user_id,
                RepoAccess.repository_id == repository_id,
            )
        )
        await session.commit()
        raise


async def disconnect_repository(
    session: AsyncSession, user_id: int, repository_id: int
) -> None:
    """Remove the user's access and their conversations about the repository.

    When nobody is connected any more, the repository's indexed code is deleted
    too, so that private code is not kept without a reason.
    """
    # The lock stops someone else from connecting between the check and delete.
    repository = await session.scalar(
        select(Repository)
        .join(RepoAccess, RepoAccess.repository_id == Repository.id)
        .where(RepoAccess.user_id == user_id, Repository.id == repository_id)
        .with_for_update(of=Repository)
    )
    if repository is None:
        raise RepositoryNotFoundError
    for model in (Conversation, RepoAccess):
        await session.execute(
            delete(model).where(
                model.user_id == user_id, model.repository_id == repository_id
            )
        )
    still_used = await session.scalar(
        select(RepoAccess.user_id)
        .where(RepoAccess.repository_id == repository_id)
        .limit(1)
    )
    if still_used is None:
        await session.delete(repository)
    await session.commit()


async def _save_details(session: AsyncSession, details: GitHubRepository) -> Repository:
    """Create or update the row for a GitHub repository."""
    values = {
        "full_name": details.full_name,
        "is_private": details.private,
        "default_branch": details.default_branch,
    }
    return await session.scalar(
        insert(Repository)
        .values(github_id=details.id, **values)
        .on_conflict_do_update(
            index_elements=[Repository.github_id],
            set_={**values, "updated_at": func.now()},
        )
        .returning(Repository),
        execution_options={"populate_existing": True},
    )
