"""Starting indexing and following its progress."""

from datetime import datetime

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, ConfigDict

from app.api.dependencies import CurrentUser, SettingsDep
from app.api.repositories import AccessibleRepository
from app.core.database import SessionDep
from app.models import JobStatus
from app.services import jobs
from app.services.limits import check_index_limit

router = APIRouter(prefix="/repositories/{repository_id}/index", tags=["indexing"])


class IndexJobResponse(BaseModel):
    """An indexing job and its progress."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    status: JobStatus
    files_done: int
    files_total: int
    attempts: int
    commit_sha: str | None
    error: str | None
    created_at: datetime
    finished_at: datetime | None


@router.post("", status_code=status.HTTP_202_ACCEPTED)
async def start_indexing(
    repository: AccessibleRepository,
    user: CurrentUser,
    session: SessionDep,
    settings: SettingsDep,
) -> IndexJobResponse:
    """Ask for the newest code to be indexed.

    The worker does the work, so this answers immediately. If a job is already
    waiting or running, that one is returned.
    """
    await check_index_limit(session, user.id, settings.daily_index_limit)
    job = await jobs.enqueue(session, repository.id, user.id)
    return IndexJobResponse.model_validate(job)


@router.get("")
async def get_progress(
    repository: AccessibleRepository, session: SessionDep
) -> IndexJobResponse:
    """Return the most recent indexing job."""
    job = await jobs.latest(session, repository.id)
    if job is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not indexed yet")
    return IndexJobResponse.model_validate(job)
