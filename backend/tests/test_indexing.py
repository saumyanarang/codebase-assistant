"""Tests for indexing jobs, from the API request to the stored chunks."""

import asyncio
from datetime import UTC, datetime, timedelta

import httpx2 as httpx
import pytest
from conftest import sign_in
from factories import make_repository
from fake_embedder import FakeEmbedder
from fake_github import FakeGitHub
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.models import Chunk, File, IndexJob, JobStatus, RepoAccess, Repository
from app.services import jobs
from app.services.embeddings import EmbeddingConfigurationError, EmbeddingError
from app.services.indexing import Indexer
from app.services.jobs import JobLostError

pytestmark = pytest.mark.anyio

FILES = {
    "app.py": "import os\n\ndef hello():\n    return 'hello'\n",
    "pkg/tools.py": "class Tool:\n    def use(self):\n        pass\n",
    "venv/ignored.py": "x = 1\n",
}


@pytest.fixture
async def index_url(api: httpx.AsyncClient, github: FakeGitHub) -> str:
    """Sign in, connect a repository with FILES, and return its index URL."""
    github.add_repository(11, "octocat/hello")
    github.files = dict(FILES)
    await sign_in(api, github)
    response = await api.post("/repositories", json={"github_id": 11})
    return f"/repositories/{response.json()['id']}/index"


async def stored(session: AsyncSession) -> dict[str, list[tuple]]:
    """Return the stored chunks of each file."""
    rows = await session.execute(
        select(File.path, Chunk.symbol, Chunk.start_line, Chunk.end_line)
        .join(Chunk, Chunk.file_id == File.id)
        .order_by(File.path, Chunk.start_line)
    )
    result: dict[str, list[tuple]] = {}
    for path, *chunk in rows:
        result.setdefault(path, []).append(tuple(chunk))
    return result


async def make_job_ready(session: AsyncSession) -> None:
    """Skip the wait before a retry."""
    await session.execute(
        update(IndexJob).values(run_after=datetime(2020, 1, 1, tzinfo=UTC))
    )
    await session.commit()


async def test_indexing_stores_chunks_and_reports_progress(
    api: httpx.AsyncClient, index_url: str, indexer: Indexer, db_session: AsyncSession
) -> None:
    assert (await api.get(index_url)).status_code == 404
    started = await api.post(index_url)
    assert started.status_code == 202
    assert started.json()["status"] == "queued"

    assert await indexer.run_next()

    job = (await api.get(index_url)).json()
    assert (job["status"], job["files_done"], job["files_total"]) == ("succeeded", 2, 2)
    assert job["commit_sha"] == "a" * 40
    assert await stored(db_session) == {
        "app.py": [(None, 1, 1), ("hello", 3, 4)],
        "pkg/tools.py": [("Tool", 1, 1), ("Tool.use", 2, 3)],
    }
    repository = (await api.get(index_url.removesuffix("/index"))).json()
    assert repository["indexed_commit_sha"] == "a" * 40
    assert not await indexer.run_next()


async def test_asking_twice_gives_the_same_job(
    api: httpx.AsyncClient, index_url: str
) -> None:
    first, second = [(await api.post(index_url)).json()["id"] for _ in range(2)]
    assert first == second


async def test_reindexing_embeds_only_what_changed(
    api: httpx.AsyncClient,
    index_url: str,
    indexer: Indexer,
    github: FakeGitHub,
    embedder: FakeEmbedder,
    db_session: AsyncSession,
) -> None:
    await api.post(index_url)
    await indexer.run_next()
    embedder.documents.clear()

    github.commit_sha = "b" * 40
    github.files = {"app.py": "def bye(): ...\n", "new.py": "x = 1\n"} | {
        "pkg/tools.py": FILES["pkg/tools.py"]
    }
    del github.files["new.py"]
    github.files["renamed.py"] = "y = 1\n"
    await api.post(index_url)
    await indexer.run_next()

    assert [text.split("\n")[0] for text in embedder.documents] == [
        "app.py",
        "renamed.py",
    ]
    assert set(await stored(db_session)) == {"app.py", "pkg/tools.py", "renamed.py"}

    # Files deleted from the repository disappear from the index.
    github.commit_sha = "c" * 40
    github.files = {"app.py": "def bye(): ...\n"}
    await api.post(index_url)
    await indexer.run_next()
    assert set(await stored(db_session)) == {"app.py"}
    assert (await api.get(index_url)).json()["commit_sha"] == "c" * 40


async def test_temporary_failures_are_retried_and_keep_the_old_index(
    api: httpx.AsyncClient,
    index_url: str,
    indexer: Indexer,
    github: FakeGitHub,
    embedder: FakeEmbedder,
    db_session: AsyncSession,
) -> None:
    await api.post(index_url)
    await indexer.run_next()
    before = await stored(db_session)
    github.files["app.py"] = "changed = 1\n"
    embedder.error = EmbeddingError("private detail")
    await api.post(index_url)

    for attempt in (1, 2, 3):
        assert await indexer.run_next()
        job = (await api.get(index_url)).json()
        assert job["attempts"] == attempt
        assert job["status"] == ("failed" if attempt == 3 else "queued")
        # The next try waits first.
        assert not await indexer.run_next()
        await make_job_ready(db_session)

    assert "private detail" not in job["error"]
    assert await stored(db_session) == before
    embedder.error = None
    await api.post(index_url)
    await indexer.run_next()
    assert (await api.get(index_url)).json()["status"] == "succeeded"


async def test_permanent_failures_are_not_retried(
    api: httpx.AsyncClient, index_url: str, indexer: Indexer, embedder: FakeEmbedder
) -> None:
    embedder.error = EmbeddingConfigurationError("bad key")
    await api.post(index_url)
    await indexer.run_next()

    job = (await api.get(index_url)).json()
    assert (job["status"], job["attempts"]) == ("failed", 1)


async def test_unexpected_errors_are_not_shown_or_logged(
    api: httpx.AsyncClient,
    index_url: str,
    indexer: Indexer,
    embedder: FakeEmbedder,
    caplog: pytest.LogCaptureFixture,
) -> None:
    embedder.error = RuntimeError("quoted private code")
    await api.post(index_url)
    await indexer.run_next()

    assert "quoted private" not in (await api.get(index_url)).json()["error"]
    assert "RuntimeError" in caplog.text
    assert "quoted private" not in caplog.text


async def test_nothing_is_indexed_without_access(
    api: httpx.AsyncClient, index_url: str, indexer: Indexer, db_session: AsyncSession
) -> None:
    await api.post(index_url)
    await db_session.execute(delete(RepoAccess))
    await db_session.commit()

    await indexer.run_next()

    job = await db_session.scalar(select(IndexJob))
    assert job.status is JobStatus.FAILED
    assert await stored(db_session) == {}


async def test_shutdown_gives_the_job_back(
    api: httpx.AsyncClient, index_url: str, indexer: Indexer, embedder: FakeEmbedder
) -> None:
    embedder.error = asyncio.CancelledError()
    await api.post(index_url)
    with pytest.raises(asyncio.CancelledError):
        await indexer.run_next()

    job = (await api.get(index_url)).json()
    assert (job["status"], job["attempts"]) == ("queued", 0)


async def test_a_dead_workers_job_is_taken_over(
    api: httpx.AsyncClient, index_url: str, db_session: AsyncSession
) -> None:
    await api.post(index_url)
    first = await jobs.claim(db_session)
    assert await jobs.claim(db_session) is None

    expired = datetime.now(UTC) - timedelta(minutes=1)
    await db_session.execute(update(IndexJob).values(lease_expires_at=expired))
    await db_session.commit()
    second = await jobs.claim(db_session)

    assert (second.id, second.attempt) == (first.id, 2)
    # The first worker wakes up again, and must not disturb the second.
    with pytest.raises(JobLostError):
        await jobs.report_progress(db_session, first, 1, 1)


async def test_a_job_that_keeps_killing_workers_is_given_up(
    api: httpx.AsyncClient, index_url: str, db_session: AsyncSession
) -> None:
    await api.post(index_url)
    await db_session.execute(
        update(IndexJob).values(
            status=JobStatus.RUNNING,
            attempts=jobs.MAX_ATTEMPTS,
            lease_expires_at=datetime.now(UTC) - timedelta(minutes=1),
        )
    )
    await db_session.commit()

    assert await jobs.claim(db_session) is None
    assert (await api.get(index_url)).json()["status"] == "failed"


async def test_two_workers_never_get_the_same_job(engine: AsyncEngine) -> None:
    """Uses two real connections, so the data is committed and then removed."""
    async with AsyncSession(engine) as one, AsyncSession(engine) as two:
        repository = make_repository(github_id=777)
        one.add(repository)
        await one.flush()
        one.add(IndexJob(repository_id=repository.id))
        await one.commit()
        try:
            claims = await asyncio.gather(jobs.claim(one), jobs.claim(two))
            assert sorted(claim is None for claim in claims) == [False, True]
        finally:
            await one.execute(delete(Repository).where(Repository.github_id == 777))
            await one.commit()
