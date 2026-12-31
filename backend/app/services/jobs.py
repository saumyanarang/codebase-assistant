"""The queue of indexing jobs, kept in PostgreSQL.

A worker claims a job for a limited time (a lease) and keeps extending it. If the
worker dies, the lease runs out and another worker takes over. The number of
attempts identifies each claim, so the old worker can no longer change the job.
"""

from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from sqlalchemy import and_, func, or_, select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import IndexJob, JobStatus

LEASE = timedelta(minutes=10)
MAX_ATTEMPTS = 3
FIRST_RETRY_DELAY = timedelta(seconds=30)
UNFINISHED = text("status IN ('queued', 'running')")


class JobLostError(Exception):
    """The job was deleted or taken over by another worker. Stop working on it."""


@dataclass(frozen=True)
class ClaimedJob:
    """A job that this worker may work on."""

    id: int
    attempt: int
    repository_id: int
    user_id: int | None


async def enqueue(session: AsyncSession, repository_id: int, user_id: int) -> IndexJob:
    """Add a job, or return the unfinished one the repository already has."""
    created = await session.scalar(
        insert(IndexJob)
        .values(repository_id=repository_id, requested_by_id=user_id)
        .on_conflict_do_nothing(
            index_elements=[IndexJob.repository_id], index_where=UNFINISHED
        )
        .returning(IndexJob)
    )
    await session.commit()
    if created is not None:
        return created
    existing = await latest(session, repository_id)
    if existing is None:
        raise JobLostError
    return existing


async def latest(session: AsyncSession, repository_id: int) -> IndexJob | None:
    """Return the repository's most recent job."""
    return await session.scalar(
        select(IndexJob)
        .where(IndexJob.repository_id == repository_id)
        .order_by(IndexJob.id.desc())
        .limit(1)
    )


async def claim(session: AsyncSession) -> ClaimedJob | None:
    """Take the next job that is ready, or return None."""
    while True:
        job = await session.scalar(
            select(IndexJob)
            .where(
                or_(
                    and_(
                        IndexJob.status == JobStatus.QUEUED,
                        IndexJob.run_after <= func.now(),
                    ),
                    and_(
                        IndexJob.status == JobStatus.RUNNING,
                        IndexJob.lease_expires_at < func.now(),
                    ),
                )
            )
            .order_by(IndexJob.run_after)
            .limit(1)
            # Lock the row, and skip rows that other workers have locked.
            .with_for_update(skip_locked=True)
        )
        if job is None:
            await session.rollback()
            return None
        if job.attempts < MAX_ATTEMPTS:
            break
        # Its last worker died every time, so something about it is harmful.
        job.status = JobStatus.FAILED
        job.error = "Indexing stopped unexpectedly."
        job.finished_at = func.now()
        await session.commit()

    job.status = JobStatus.RUNNING
    job.attempts += 1
    job.started_at = func.now()
    job.lease_expires_at = func.now() + LEASE
    job.files_done = job.files_total = 0
    job.error = None
    claimed = ClaimedJob(job.id, job.attempts, job.repository_id, job.requested_by_id)
    await session.commit()
    return claimed


async def report_progress(
    session: AsyncSession, job: ClaimedJob, files_done: int, files_total: int
) -> None:
    """Save the progress and extend the lease."""
    await _change(
        session,
        job,
        files_done=files_done,
        files_total=files_total,
        lease_expires_at=func.now() + LEASE,
    )
    await session.commit()


async def mark_succeeded(
    session: AsyncSession, job: ClaimedJob, commit_sha: str
) -> None:
    """Finish the job. Does not commit, so it can be saved with the results."""
    await _change(
        session,
        job,
        status=JobStatus.SUCCEEDED,
        commit_sha=commit_sha,
        files_done=IndexJob.files_total,
        finished_at=func.now(),
    )


async def mark_failed(
    session: AsyncSession, job: ClaimedJob, error: str, *, retry: bool
) -> None:
    """Record a failure. Temporary ones are tried again after a growing delay."""
    if retry and job.attempt < MAX_ATTEMPTS:
        delay = FIRST_RETRY_DELAY * 2 ** (job.attempt - 1)
        await _change(
            session,
            job,
            status=JobStatus.QUEUED,
            error=error,
            run_after=func.now() + delay,
        )
    else:
        await _change(
            session,
            job,
            status=JobStatus.FAILED,
            error=error,
            finished_at=func.now(),
        )
    await session.commit()


async def release(session: AsyncSession, job: ClaimedJob) -> None:
    """Give an unfinished job back, because this worker is shutting down."""
    await _change(session, job, status=JobStatus.QUEUED, attempts=IndexJob.attempts - 1)
    await session.commit()


async def _change(session: AsyncSession, job: ClaimedJob, **values: Any) -> None:
    changed = await session.scalar(
        update(IndexJob)
        .where(
            IndexJob.id == job.id,
            IndexJob.attempts == job.attempt,
            IndexJob.status == JobStatus.RUNNING,
        )
        .values(**values)
        .returning(IndexJob.id),
        execution_options={"synchronize_session": False},
    )
    if changed is None:
        raise JobLostError
