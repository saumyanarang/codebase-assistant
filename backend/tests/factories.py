"""Builds valid model objects, so that tests state only what matters to them."""

from app.models import Chunk, ChunkKind, File, Repository, User


def make_user(github_id: int = 1, github_login: str = "octocat") -> User:
    return User(github_id=github_id, github_login=github_login)


def make_repository(github_id: int = 1, full_name: str = "octocat/hello") -> Repository:
    return Repository(
        github_id=github_id,
        full_name=full_name,
        is_private=True,
        default_branch="main",
    )


def make_file(repository: Repository, path: str = "app.py") -> File:
    """Build a file. The repository must already have an ID."""
    return File(
        repository_id=repository.id, path=path, content_hash="hash", line_count=10
    )


def make_chunk(start_line: int = 1, end_line: int = 2) -> Chunk:
    return Chunk(
        kind=ChunkKind.FUNCTION,
        symbol="hello",
        start_line=start_line,
        end_line=end_line,
        content="def hello():\n    pass",
        embedding=[0.0] * 1024,
    )
