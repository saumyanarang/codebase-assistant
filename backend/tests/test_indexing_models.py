"""Tests for the rules the database enforces on files, chunks and jobs."""

import pytest
from factories import make_chunk, make_file, make_repository, make_user
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Chunk, File, IndexJob, JobStatus, Repository

pytestmark = pytest.mark.anyio


@pytest.fixture
async def repository(db_session: AsyncSession) -> Repository:
    repository = make_repository()
    db_session.add(repository)
    await db_session.flush()
    return repository


async def test_deleting_a_repository_deletes_everything_indexed_from_it(
    db_session: AsyncSession, repository: Repository
) -> None:
    file = make_file(repository)
    file.chunks = [make_chunk()]
    db_session.add_all([file, IndexJob(repository_id=repository.id)])
    await db_session.commit()

    await db_session.delete(repository)
    await db_session.commit()

    for model in (File, Chunk, IndexJob):
        count = await db_session.scalar(select(func.count()).select_from(model))
        assert count == 0, model


async def test_a_path_appears_once_per_repository(
    db_session: AsyncSession, repository: Repository
) -> None:
    other = make_repository(github_id=2)
    db_session.add(other)
    await db_session.flush()
    db_session.add_all([make_file(repository), make_file(other)])
    await db_session.flush()

    db_session.add(make_file(repository))
    with pytest.raises(IntegrityError, match="uq_files_repository_id_path"):
        await db_session.flush()


@pytest.mark.parametrize(("start_line", "end_line"), [(0, 1), (5, 4)])
async def test_impossible_line_ranges_are_rejected(
    db_session: AsyncSession, repository: Repository, start_line: int, end_line: int
) -> None:
    file = make_file(repository)
    file.chunks = [make_chunk(start_line, end_line)]
    db_session.add(file)

    with pytest.raises(IntegrityError, match="valid_line_range"):
        await db_session.flush()


async def test_new_jobs_start_queued_with_no_progress(
    db_session: AsyncSession, repository: Repository
) -> None:
    job = IndexJob(repository_id=repository.id)
    db_session.add(job)
    await db_session.flush()

    assert job.status is JobStatus.QUEUED
    assert (job.attempts, job.files_done, job.files_total) == (0, 0, 0)


@pytest.mark.parametrize("status", [JobStatus.QUEUED, JobStatus.RUNNING])
async def test_a_repository_has_one_unfinished_job_at_a_time(
    db_session: AsyncSession, repository: Repository, status: JobStatus
) -> None:
    finished = [
        IndexJob(repository_id=repository.id, status=JobStatus.SUCCEEDED),
        IndexJob(repository_id=repository.id, status=JobStatus.FAILED),
    ]
    db_session.add_all([*finished, IndexJob(repository_id=repository.id)])
    await db_session.flush()

    db_session.add(IndexJob(repository_id=repository.id, status=status))
    with pytest.raises(IntegrityError, match="uq_index_jobs_active_repository"):
        await db_session.flush()


async def test_unknown_status_is_rejected_by_the_database(
    db_session: AsyncSession, repository: Repository
) -> None:
    insert = text("INSERT INTO index_jobs (repository_id, status) VALUES (:id, 'odd')")

    with pytest.raises(IntegrityError, match="ck_index_jobs_status"):
        await db_session.execute(insert, {"id": repository.id})


async def test_jobs_outlive_the_user_who_requested_them(
    db_session: AsyncSession, repository: Repository
) -> None:
    user = make_user()
    db_session.add(user)
    await db_session.flush()
    job = IndexJob(repository_id=repository.id, requested_by_id=user.id)
    db_session.add(job)
    await db_session.commit()

    await db_session.delete(user)
    await db_session.commit()
    await db_session.refresh(job)

    assert job.requested_by_id is None
