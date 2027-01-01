"""Finds the pieces of code that are most relevant to a question.

Two searches run together. Vector search finds code with a similar meaning, even
if it uses other words. Keyword search finds exact names, which vectors can miss.
"""

import re
from dataclasses import dataclass, replace
from itertools import zip_longest
from pathlib import PurePosixPath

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

# A question made only of these, and at least one topic, is about the whole repository.
# No single piece of code resembles it, so searching finds little of use.
OVERVIEW_TOPICS = frozenset(
    "app application architecture codebase components modules overview parts program "
    "project repo repository structure system".split()
)
OVERVIEW_WORDS = OVERVIEW_TOPICS | frozenset(
    "about begin brief briefly describe describing design detail detailed different "
    "entire fit full general give high key level main major me organised organized "
    "please purpose quick start starts structured summarise summarize summary "
    "together understand walk whole through".split()
)
# Limits for an overview, so that it shows many files instead of a few long ones.
OVERVIEW_FILES = 400
OPENING_LINES = 10
DOCUMENT_LINES = 30
ENTRY_LINES = 60
# Tests and migrations say little about how the program works.
SIDE_PATHS = r"(^|/)(tests?|migrations|__tests__)/|\.(test|spec)\.[jt]sx?$"
# The files of which an overview may use more than the beginning.
DETAILED_PATHS = r"^readme\.|(^|/)(__main__|app|cli|index|main|manage|server)\.[a-z]+$"
ENTRY_NAMES = frozenset("__main__ app cli index main manage server".split())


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
    allowed = _allowed_for_user(user_id, repository_id)
    return await _search(session, allowed, question, vector)


async def search_public(
    session: AsyncSession, *, repository_id: int, question: str, vector: list[float]
) -> list[RetrievedChunk]:
    """Do the same for a visitor who has not signed in.

    The query itself finds nothing if the repository is private.
    """
    return await _search(session, _allowed_for_all(repository_id), question, vector)


async def overview(
    session: AsyncSession, *, user_id: int, repository_id: int
) -> list[RetrievedChunk]:
    """Return pieces that together show what the whole repository is."""
    return await _overview(session, _allowed_for_user(user_id, repository_id))


async def overview_public(
    session: AsyncSession, *, repository_id: int
) -> list[RetrievedChunk]:
    """Do the same for a visitor. Finds nothing if the repository is private."""
    return await _overview(session, _allowed_for_all(repository_id))


def _allowed_for_user(user_id: int, repository_id: int) -> Select[tuple[int]]:
    return (
        select(Chunk.id)
        .join(File, File.id == Chunk.file_id)
        .join(RepoAccess, RepoAccess.repository_id == File.repository_id)
        .where(File.repository_id == repository_id, RepoAccess.user_id == user_id)
    )


def _allowed_for_all(repository_id: int) -> Select[tuple[int]]:
    return (
        select(Chunk.id)
        .join(File, File.id == Chunk.file_id)
        .join(Repository, Repository.id == File.repository_id)
        .where(Repository.id == repository_id, Repository.is_private.is_(False))
    )


def is_overview_question(question: str) -> bool:
    """Return whether a question is about the repository as a whole."""
    words = set(_words(question)) - STOP_WORDS
    return words <= OVERVIEW_WORDS and not words.isdisjoint(OVERVIEW_TOPICS)


async def _overview(
    session: AsyncSession, allowed: Select[tuple[int]]
) -> list[RetrievedChunk]:
    """Choose the README, where the program starts, and how each file begins.

    The beginning of a file usually says what it is for. The order matters: only as
    much as fits into one request reaches the model.
    """
    position = func.row_number().over(
        partition_by=Chunk.file_id, order_by=Chunk.start_line
    )
    depth = func.length(File.path) - func.length(func.replace(File.path, "/", ""))
    pieces = (
        select(
            Chunk.id,
            position.label("position"),
            func.dense_rank().over(order_by=(depth, File.path)).label("file_number"),
        )
        .join(File, File.id == Chunk.file_id)
        .where(Chunk.id.in_(allowed), File.path.op("!~*")(SIDE_PATHS))
        .cte("pieces")
    )
    rows = await session.execute(
        select(
            Repository.full_name,
            Repository.indexed_commit_sha,
            File.path,
            Chunk.symbol,
            Chunk.start_line,
            Chunk.end_line,
            Chunk.content,
        )
        .select_from(pieces)
        .join(Chunk, Chunk.id == pieces.c.id)
        .join(File, File.id == Chunk.file_id)
        .join(Repository, Repository.id == File.repository_id)
        .where(
            pieces.c.file_number <= OVERVIEW_FILES,
            or_(pieces.c.position == 1, File.path.op("~*")(DETAILED_PATHS)),
        )
        .order_by(pieces.c.file_number, pieces.c.position)
    )
    files: dict[str, list[RetrievedChunk]] = {}
    for row in rows:
        chunk = RetrievedChunk(*row)
        files.setdefault(chunk.path, []).append(chunk)

    documents: list[RetrievedChunk] = []
    entries: list[RetrievedChunk] = []
    folders: dict[PurePosixPath, list[RetrievedChunk]] = {}
    for path, chunks in files.items():
        file = PurePosixPath(path)
        if path.lower().startswith("readme."):
            documents += [_beginning(c, DOCUMENT_LINES) for c in chunks[:3]]
            continue
        if file.stem.lower() in ENTRY_NAMES:
            # The longest piece is usually the one that connects the others.
            longest = max(chunks, key=lambda c: c.end_line - c.start_line)
            entries.append(_beginning(longest, ENTRY_LINES))
            chunks = [c for c in chunks if c is not longest]
        if chunks:
            opening = _beginning(chunks[0], OPENING_LINES)
            folders.setdefault(file.parent, []).append(opening)
    # One file of every folder, then a second of every folder, and so on.
    rounds = zip_longest(*folders.values())
    openings = [chunk for turn in rounds for chunk in turn if chunk is not None]
    return documents + entries[:3] + openings


def _beginning(chunk: RetrievedChunk, lines: int) -> RetrievedChunk:
    """Shorten a chunk to its first lines, so that it can still be cited."""
    kept = chunk.content.split("\n")[:lines]
    while len(kept) > 1 and not kept[-1].strip():
        kept.pop()
    return replace(
        chunk, content="\n".join(kept), end_line=chunk.start_line + len(kept) - 1
    )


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
    words = dict.fromkeys(_words(question))
    return [w for w in words if w not in STOP_WORDS and len(w) > 1]


def _words(text: str) -> list[str]:
    spaced = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", text)
    return re.findall(r"[a-z0-9]+", spaced.lower())


def _fused_score(*ranks: int | None) -> float:
    """Combine ranks (reciprocal rank fusion).

    The two searches score on scales that cannot be compared, but ranks can.
    Doing well in both beats doing well in one.
    """
    return sum(1 / (RANK_CONSTANT + rank) for rank in ranks if rank is not None)
