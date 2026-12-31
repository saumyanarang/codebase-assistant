"""The index_jobs table."""

from datetime import datetime
from enum import StrEnum

from sqlalchemy import CheckConstraint, ForeignKey, Identity, Index, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, text_enum


class JobStatus(StrEnum):
    """Where an indexing job is in its life."""

    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class IndexJob(TimestampMixin, Base):
    """One request to index a repository, and how far it has got."""

    __tablename__ = "index_jobs"
    __table_args__ = (
        # At most one unfinished job per repository, even if two people ask at
        # the same moment.
        Index(
            "uq_index_jobs_active_repository",
            "repository_id",
            unique=True,
            postgresql_where=text("status IN ('queued', 'running')"),
        ),
        # Finds the latest job of a repository.
        Index("ix_index_jobs_repository_id_id", "repository_id", "id"),
        # Finds the next job for the worker. Finished jobs are left out.
        Index(
            "ix_index_jobs_unfinished",
            "run_after",
            postgresql_where=text("status IN ('queued', 'running')"),
        ),
        CheckConstraint("attempts >= 0", name="attempts_not_negative"),
        CheckConstraint(
            "files_done >= 0 AND files_done <= files_total", name="valid_progress"
        ),
    )

    id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    repository_id: Mapped[int] = mapped_column(
        ForeignKey("repositories.id", ondelete="CASCADE")
    )
    # The worker reads GitHub as this person, so it sees only what they may see.
    requested_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    status: Mapped[JobStatus] = mapped_column(
        text_enum(JobStatus, "status"), server_default=JobStatus.QUEUED.value
    )
    attempts: Mapped[int] = mapped_column(server_default="0")
    # Not started before this time. Retries move it into the future.
    run_after: Mapped[datetime] = mapped_column(server_default=text("now()"))
    # A running job whose lease has passed belonged to a worker that died.
    lease_expires_at: Mapped[datetime | None]
    files_total: Mapped[int] = mapped_column(server_default="0")
    files_done: Mapped[int] = mapped_column(server_default="0")
    # The Git commit that was indexed.
    commit_sha: Mapped[str | None]
    # Safe to show to users: never raw exception text.
    error: Mapped[str | None]
    started_at: Mapped[datetime | None]
    finished_at: Mapped[datetime | None]
