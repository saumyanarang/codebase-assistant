"""Indexes a repository: download, filter, chunk, embed, save."""

import asyncio
import contextlib
import hashlib
import logging
import tempfile
import traceback
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.security import TokenCipher
from app.models import Chunk, File, Repository
from app.services import jobs
from app.services.accounts import get_access_token
from app.services.archive import (
    MAX_ARCHIVE_BYTES,
    ArchiveError,
    SourceFile,
    read_source_files,
)
from app.services.chunking import CodeChunk, chunk_file
from app.services.embeddings import (
    EMBEDDING_MODEL,
    Embedder,
    EmbeddingConfigurationError,
    EmbeddingError,
    EmbeddingLimitError,
)
from app.services.github import (
    GitHubAuthError,
    GitHubClient,
    GitHubError,
    GitHubNotFoundError,
    GitHubTooLargeError,
)
from app.services.jobs import ClaimedJob, JobLostError
from app.services.repositories import RepositoryNotFoundError, get_accessible

logger = logging.getLogger(__name__)

# Change this when filtering or chunking changes, so every file is indexed again.
PIPELINE_VERSION = "1"
MAX_CHUNKS = 20_000
ROWS_PER_INSERT = 200


@dataclass(frozen=True)
class PreparedFile:
    """A file that is ready to be compared with what is already indexed."""

    path: str
    content_hash: str
    line_count: int
    chunks: list[CodeChunk]


class Indexer:
    """Runs indexing jobs."""

    def __init__(
        self,
        sessions: async_sessionmaker[AsyncSession],
        github: GitHubClient,
        cipher: TokenCipher,
        embedder: Embedder,
    ) -> None:
        self._sessions = sessions
        self._github = github
        self._cipher = cipher
        self._embedder = embedder

    async def run_next(self) -> bool:
        """Run one job if there is one. Returns whether there was."""
        async with self._sessions() as session:
            job = await jobs.claim(session)
        if job is None:
            return False
        logger.info("Job %s: started, attempt %s", job.id, job.attempt)
        try:
            await self._run(job)
            logger.info("Job %s: succeeded", job.id)
        except JobLostError:
            logger.warning("Job %s: no longer ours, stopping", job.id)
        except asyncio.CancelledError:
            logger.info("Job %s: given back because of shutdown", job.id)
            with contextlib.suppress(JobLostError):
                async with self._sessions() as session:
                    await jobs.release(session, job)
            raise
        except Exception as error:
            await self._fail(job, error)
        return True

    async def _fail(self, job: ClaimedJob, error: Exception) -> None:
        message, retry = _explain(error)
        # Messages of unexpected errors may quote private code or tokens, so log
        # only the type and where it happened.
        logger.error("Job %s: %s", job.id, type(error).__name__)
        if message == UNEXPECTED:
            logger.error("%s", "".join(traceback.format_tb(error.__traceback__)))
        try:
            async with self._sessions() as session:
                await jobs.mark_failed(session, job, message, retry=retry)
        except JobLostError:
            logger.warning("Job %s: no longer ours, stopping", job.id)

    async def _run(self, job: ClaimedJob) -> None:
        commit_sha, files = await self._download(job)

        async with self._sessions() as session:
            rows = await session.execute(
                select(File.path, File.content_hash).where(
                    File.repository_id == job.repository_id
                )
            )
            indexed = {path: content_hash for path, content_hash in rows}
        # Unchanged files keep their chunks, which saves time and money.
        changed = [f for f in files if indexed.get(f.path) != f.content_hash]
        if sum(len(file.chunks) for file in changed) > MAX_CHUNKS:
            raise ArchiveError("The repository has too much code to index.")

        vectors = await self._embed(job, changed, len(files))
        removed = set(indexed) - {file.path for file in files}
        await self._save(job, commit_sha, changed, vectors, removed)

    async def _download(self, job: ClaimedJob) -> tuple[str, list[PreparedFile]]:
        """Fetch the newest code, as the user who asked for the indexing."""
        if job.user_id is None:
            raise RepositoryNotFoundError
        async with self._sessions() as session:
            repository = await get_accessible(
                session, self._cipher, self._github, job.user_id, job.repository_id
            )
            github_id = repository.github_id
            token = await get_access_token(
                session, self._cipher, self._github, job.user_id
            )
        details = await self._github.get_repository(token, github_id)
        commit_sha = await self._github.get_commit_sha(
            token, github_id, details.default_branch
        )
        with tempfile.TemporaryDirectory() as directory:
            archive = Path(directory) / "archive.tar.gz"
            await self._github.download_archive(
                token, github_id, commit_sha, archive, MAX_ARCHIVE_BYTES
            )
            # Parsing keeps the processor busy, so do it outside the event loop.
            files = await asyncio.to_thread(_prepare_files, archive)
        return commit_sha, files

    async def _embed(
        self, job: ClaimedJob, files: list[PreparedFile], total: int
    ) -> list[list[float]]:
        """Embed every chunk of the files, reporting progress along the way."""
        texts = [_embedding_text(f, chunk) for f in files for chunk in f.chunks]
        # The number of chunks up to and including each file.
        ends: list[int] = []
        for file in files:
            ends.append((ends[-1] if ends else 0) + len(file.chunks))
        unchanged = total - len(files)

        async def report(embedded: int) -> None:
            done = unchanged + sum(end <= embedded for end in ends)
            async with self._sessions() as session:
                await jobs.report_progress(session, job, done, total)

        vectors: list[list[float]] = []
        await report(0)
        async for batch in self._embedder.embed_documents(texts):
            vectors += batch
            # This also extends the lease, so a slow job is not taken over.
            await report(len(vectors))
        return vectors

    async def _save(
        self,
        job: ClaimedJob,
        commit_sha: str,
        files: list[PreparedFile],
        vectors: list[list[float]],
        removed: set[str],
    ) -> None:
        """Replace the changed files in one transaction.

        Searches see either the old index or the new one, never a mixture.
        """
        async with self._sessions() as session, session.begin():
            # First, because it also locks the job and proves it is still ours.
            await jobs.mark_succeeded(session, job, commit_sha)
            outdated = removed | {file.path for file in files}
            await session.execute(
                delete(File).where(
                    File.repository_id == job.repository_id, File.path.in_(outdated)
                )
            )
            if files:
                rows = await session.execute(
                    insert(File).returning(File.path, File.id),
                    [
                        {
                            "repository_id": job.repository_id,
                            "path": file.path,
                            "content_hash": file.content_hash,
                            "line_count": file.line_count,
                        }
                        for file in files
                    ],
                )
                file_ids = {path: file_id for path, file_id in rows}
                pairs = [(file_ids[f.path], chunk) for f in files for chunk in f.chunks]
                chunk_rows = [
                    {
                        "file_id": file_id,
                        "kind": chunk.kind,
                        "symbol": chunk.symbol,
                        "start_line": chunk.start_line,
                        "end_line": chunk.end_line,
                        "content": chunk.content,
                        "embedding": vector,
                    }
                    for (file_id, chunk), vector in zip(pairs, vectors, strict=True)
                ]
                for start in range(0, len(chunk_rows), ROWS_PER_INSERT):
                    await session.execute(
                        insert(Chunk), chunk_rows[start : start + ROWS_PER_INSERT]
                    )
            await session.execute(
                update(Repository)
                .where(Repository.id == job.repository_id)
                .values(indexed_commit_sha=commit_sha, indexed_at=func.now())
            )


UNEXPECTED = "Something went wrong while indexing."


def _explain(error: Exception) -> tuple[str, bool]:
    """Return a message that is safe for users, and whether to try again."""
    match error:
        case ArchiveError():
            return str(error), False
        case GitHubTooLargeError():
            return "The repository is too large to index.", False
        case GitHubAuthError():
            return "GitHub access has ended. Sign in again, then retry.", False
        case GitHubNotFoundError() | RepositoryNotFoundError():
            return "The repository is empty or no longer accessible.", False
        case GitHubError():
            return "GitHub is not available right now.", True
        case EmbeddingConfigurationError():
            return "The embedding service is not set up correctly.", False
        case EmbeddingLimitError():
            return "The embedding service's rate limit is reached.", True
        case EmbeddingError():
            return "The embedding service is not available right now.", True
        case _:
            return UNEXPECTED, True


def _prepare_files(archive: Path) -> list[PreparedFile]:
    return [_prepare(file) for file in read_source_files(archive)]


def _prepare(file: SourceFile) -> PreparedFile:
    # Anything that affects the stored result is part of the fingerprint.
    fingerprint = "\0".join((PIPELINE_VERSION, EMBEDDING_MODEL, file.text))
    return PreparedFile(
        path=file.path,
        content_hash=hashlib.sha256(fingerprint.encode()).hexdigest(),
        # A final newline ends the last line. It does not start another one.
        line_count=len(file.text.removesuffix("\n").split("\n")),
        chunks=chunk_file(file.path, file.text),
    )


def _embedding_text(file: PreparedFile, chunk: CodeChunk) -> str:
    """Add the file and symbol names, which often say what the code is for."""
    return f"{file.path}\n{chunk.symbol or ''}\n{chunk.content}"
