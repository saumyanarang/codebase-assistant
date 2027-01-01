"""Finds the pieces of code that are most relevant to a question.

Two searches run together. Vector search finds code with a similar meaning, even
if it uses other words. Keyword search finds exact names, which vectors can miss.
"""

import re
from dataclasses import dataclass

from sqlalchemy import Select, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Chunk, File, RepoAccess, Repository

CANDIDATES_PER_SEARCH = 30
MAX_RESULTS = 12
# The usual constant for this formula. A larger one makes top ranks matter less.
RANK_CONSTANT = 60

# Words that say nothing about which code is meant.
STOP_WORDS = frozenset(
    "a an and are as at be by can code do does explain file find for from function "
    "get gets has have how i if in is it its me my of on or show tell that the "
    "their there these this to use used uses was we what when where which who why "
    "will with work works you".split()
)


@dataclass(frozen=True)
class RetrievedChunk:
    """A chunk of code together with where it comes from."""

    repository: str
    commit_sha: str
    path: str
    symbol: str | None
    start_line: int
    end_line: int
    content: str


async def search(
    session: AsyncSession,
    *,
    user_id: int,
    repository_id: int,
    question: str,
    vector: list[float],
) -> list[RetrievedChunk]:
    """Return the best chunks, most relevant first.

    Access is part of the query itself, so a mistake elsewhere cannot make this
    return code from a repository the user may not see.
    """
    allowed = (
        select(Chunk.id)
        .join(File, File.id == Chunk.file_id)
        .join(RepoAccess, RepoAccess.repository_id == File.repository_id)
        .where(File.repository_id == repository_id, RepoAccess.user_id == user_id)
    )
    return await _search(session, allowed, question, vector)


async def search_public(
    session: AsyncSession, *, repository_id: int, question: str, vector: list[float]
) -> list[RetrievedChunk]:
    """Do the same for a visitor who has not signed in.

    The query itself finds nothing if the repository is private.
    """
    allowed = (
        select(Chunk.id)
        .join(File, File.id == Chunk.file_id)
        .join(Repository, Repository.id == File.repository_id)
        .where(Repository.id == repository_id, Repository.is_private.is_(False))
    )
    return await _search(session, allowed, question, vector)


async def _search(
    session: AsyncSession,
    allowed: Select[tuple[int]],
    question: str,
    vector: list[float],
) -> list[RetrievedChunk]:
    """Search only the allowed chunks."""
    distance = Chunk.embedding.cosine_distance(vector)
    by_meaning = (
        allowed.add_columns(
            func.row_number().over(order_by=(distance, Chunk.id)).label("rank")
        )
        .order_by(distance, Chunk.id)
        .limit(CANDIDATES_PER_SEARCH)
        .cte("by_meaning")
    )
    query = func.to_tsquery("simple", " | ".join(keywords(question)))
    score = func.ts_rank(Chunk.search_vector, query).desc()
    by_keyword = (
        allowed.add_columns(
            func.row_number().over(order_by=(score, Chunk.id)).label("rank")
        )
        .where(Chunk.search_vector.op("@@")(query))
        .order_by(score, Chunk.id)
        .limit(CANDIDATES_PER_SEARCH)
        .cte("by_keyword")
    )
    # One statement, so that everything comes from the same version of the index
    # even if the repository is being indexed again right now.
    rows = await session.execute(
        select(
            Repository.full_name,
            Repository.indexed_commit_sha,
            File.path,
            Chunk.symbol,
            Chunk.start_line,
            Chunk.end_line,
            Chunk.content,
            by_meaning.c.rank,
            by_keyword.c.rank,
        )
        .select_from(Chunk)
        .join(File, File.id == Chunk.file_id)
        .join(Repository, Repository.id == File.repository_id)
        .outerjoin(by_meaning, by_meaning.c.id == Chunk.id)
        .outerjoin(by_keyword, by_keyword.c.id == Chunk.id)
        .where(or_(by_meaning.c.id.is_not(None), by_keyword.c.id.is_not(None)))
    )
    scored = [
        (_fused_score(meaning_rank, keyword_rank), RetrievedChunk(*columns))
        for *columns, meaning_rank, keyword_rank in rows
    ]
    scored.sort(key=lambda item: (-item[0], item[1].path, item[1].start_line))
    return [chunk for _, chunk in scored[:MAX_RESULTS]]


def keywords(question: str) -> list[str]:
    """Split a question into search words, the same way the database splits code.

    "getUserName" and "get_user_name" both become get, user and name.
    """
    spaced = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", question)
    words = re.findall(r"[a-z0-9]+", spaced.lower())
    return [w for w in dict.fromkeys(words) if w not in STOP_WORDS and len(w) > 1]


def _fused_score(*ranks: int | None) -> float:
    """Combine ranks (reciprocal rank fusion).

    The two searches score on scales that cannot be compared, but ranks can.
    Doing well in both beats doing well in one.
    """
    return sum(1 / (RANK_CONSTANT + rank) for rank in ranks if rank is not None)
