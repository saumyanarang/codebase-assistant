"""Database models.

Every model must be imported here. Alembic compares Base.metadata with the
database, and a model only appears in the metadata once it has been imported.
"""

from app.models.base import Base
from app.models.chunk import Chunk, ChunkKind
from app.models.conversation import Conversation
from app.models.demo_question import DemoQuestion
from app.models.file import File
from app.models.github_token import GitHubToken
from app.models.index_job import IndexJob, JobStatus
from app.models.message import Message, MessageRole
from app.models.repo_access import RepoAccess
from app.models.repository import Repository
from app.models.user import User
from app.models.user_session import UserSession

__all__ = [
    "Base",
    "Chunk",
    "ChunkKind",
    "Conversation",
    "DemoQuestion",
    "File",
    "GitHubToken",
    "IndexJob",
    "JobStatus",
    "Message",
    "MessageRole",
    "RepoAccess",
    "Repository",
    "User",
    "UserSession",
]
