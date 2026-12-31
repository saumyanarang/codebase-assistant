"""Listing, connecting and disconnecting repositories."""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, ConfigDict, Field

from app.api.dependencies import CurrentUser, GitHubLoginDep, GitHubTokenDep
from app.core.database import SessionDep
from app.models import Repository
from app.services import repositories as service

router = APIRouter(tags=["repositories"])


class RepositoryResponse(BaseModel):
    """A connected repository."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    github_id: int
    full_name: str
    is_private: bool
    default_branch: str
    indexed_commit_sha: str | None
    indexed_at: datetime | None


class AvailableRepository(BaseModel):
    """A repository on GitHub that the user could connect."""

    github_id: int
    full_name: str
    is_private: bool
    connected: bool


class ConnectRequest(BaseModel):
    """Which repository to connect."""

    github_id: int = Field(gt=0, lt=2**63)


async def get_repository(
    repository_id: int, session: SessionDep, user: CurrentUser, login: GitHubLoginDep
) -> Repository:
    """Return the repository in the URL, or answer 404 without access."""
    return await service.get_accessible(
        session, login.cipher, login.client, user.id, repository_id
    )


# Every endpoint that reveals something about a repository must use this.
AccessibleRepository = Annotated[Repository, Depends(get_repository)]


@router.get("/github/repositories")
async def list_available(
    session: SessionDep, user: CurrentUser, login: GitHubLoginDep, token: GitHubTokenDep
) -> list[AvailableRepository]:
    """List the GitHub repositories that the user can connect."""
    connected = {
        repository.github_id
        for repository in await service.list_connected(session, user.id)
    }
    return [
        AvailableRepository(
            github_id=item.id,
            full_name=item.full_name,
            is_private=item.private,
            connected=item.id in connected,
        )
        for item in await login.client.list_repositories(token)
    ]


@router.get("/repositories")
async def list_connected(
    session: SessionDep, user: CurrentUser
) -> list[RepositoryResponse]:
    """List the repositories the user has connected."""
    rows = await service.list_connected(session, user.id)
    return [RepositoryResponse.model_validate(row) for row in rows]


@router.post("/repositories", status_code=status.HTTP_201_CREATED)
async def connect(
    body: ConnectRequest,
    session: SessionDep,
    user: CurrentUser,
    login: GitHubLoginDep,
    token: GitHubTokenDep,
) -> RepositoryResponse:
    """Connect a repository. Doing it twice is harmless."""
    repository = await service.connect_repository(
        session, login.client, token, user.id, body.github_id
    )
    return RepositoryResponse.model_validate(repository)


@router.get("/repositories/{repository_id}")
def get_one(repository: AccessibleRepository) -> RepositoryResponse:
    """Return one connected repository."""
    return RepositoryResponse.model_validate(repository)


@router.delete("/repositories/{repository_id}", status_code=status.HTTP_204_NO_CONTENT)
async def disconnect(
    repository_id: int, session: SessionDep, user: CurrentUser
) -> None:
    """Disconnect a repository and delete the user's conversations about it."""
    await service.disconnect_repository(session, user.id, repository_id)
