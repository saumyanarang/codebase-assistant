"""Answers questions: retrieve code, ask the model, check its citations, save."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Conversation, Message, MessageRole, RepoAccess, Repository
from app.services.answer_model import (
    AnswerModel,
    ModelAnswer,
    SourceCitation,
    Turn,
    fit_sources,
)
from app.services.embeddings import Embedder
from app.services.repositories import RepositoryNotFoundError
from app.services.retrieval import (
    RetrievedChunk,
    is_overview_question,
    overview,
    overview_public,
    search,
    search_public,
)

# Earlier messages share the model's small limit with the code, so keep them short.
HISTORY_MESSAGES = 4
HISTORY_MESSAGE_CHARACTERS = 800
TITLE_CHARACTERS = 80
NOT_FOUND_ANSWER = (
    "I couldn't find enough evidence in the indexed code to answer this question."
)


class NotIndexedError(Exception):
    """The repository has to be indexed before questions can be answered."""


class ConversationNotFoundError(Exception):
    """The conversation does not exist, or is not this user's."""


@dataclass(frozen=True)
class CheckedAnswer:
    """An answer in which every paragraph has at least one real citation."""

    text: str
    citations: list[dict[str, Any]]


class QuestionService:
    """Answers questions about indexed repositories."""

    def __init__(self, embedder: Embedder, model: AnswerModel) -> None:
        self._embedder = embedder
        self._model = model

    async def ask(
        self,
        session: AsyncSession,
        *,
        user_id: int,
        repository: Repository,
        question: str,
        conversation_id: int | None = None,
    ) -> Message:
        """Answer a question and save both in a conversation.

        The caller must already have checked access to the repository.
        """
        if repository.indexed_commit_sha is None:
            raise NotIndexedError
        repository_id = repository.id
        history: list[Turn] = []
        if conversation_id is not None:
            await get_conversation(session, user_id, repository_id, conversation_id)
            history = await _recent_turns(session, conversation_id)

        # Finish the transaction, so that no database connection is kept waiting
        # during the slow requests to other services.
        await session.commit()
        if is_overview_question(question):
            sources = await overview(
                session, user_id=user_id, repository_id=repository_id
            )
        else:
            search_text = _search_text(question, history)
            sources = await search(
                session,
                user_id=user_id,
                repository_id=repository_id,
                question=search_text,
                vector=await self._embedder.embed_query(search_text),
            )
        await session.commit()
        checked = await self._write(question, sources, history)
        return await _save(
            session, user_id, repository_id, conversation_id, question, checked
        )

    async def answer_visitor(
        self,
        session: AsyncSession,
        *,
        repository_id: int,
        question: str,
        history: Sequence[Turn] = (),
    ) -> CheckedAnswer | None:
        """Answer a question about a public repository without saving anything.

        The history comes from the visitor's browser, so it may be made up. It is only
        context for the model: citations are still checked against the code.
        """
        await session.commit()
        turns = _shorten_turns(history)
        if is_overview_question(question):
            sources = await overview_public(session, repository_id=repository_id)
        else:
            search_text = _search_text(question, turns)
            sources = await search_public(
                session,
                repository_id=repository_id,
                question=search_text,
                vector=await self._embedder.embed_query(search_text),
            )
        await session.commit()
        return await self._write(question, sources, turns)

    async def _write(
        self, question: str, sources: Sequence[RetrievedChunk], history: list[Turn]
    ) -> CheckedAnswer | None:
        """Let the model answer from the sources, and keep what is supported."""
        sources = fit_sources(question, sources, history)
        if not sources:
            return None
        answer = await self._model.answer(question, sources, history)
        return check_answer(answer, sources)


def check_answer(
    answer: ModelAnswer, sources: Sequence[RetrievedChunk]
) -> CheckedAnswer | None:
    """Keep only what is supported, or return None if nothing is.

    The model can make mistakes, so its citations are not trusted. A citation must
    lie inside code that was really retrieved. A paragraph that has no valid
    citation is removed.
    """
    if not answer.answerable:
        return None
    numbers: dict[tuple[int, int, int], int] = {}
    paragraphs: list[str] = []
    for paragraph in answer.paragraphs:
        valid = [c for c in paragraph.citations if _is_valid(c, sources)]
        if not valid or not paragraph.text.strip():
            continue
        # The same lines keep the same number throughout the answer.
        used = [
            numbers.setdefault((c.source, c.start_line, c.end_line), len(numbers) + 1)
            for c in valid
        ]
        marks = "".join(f"[{number}]" for number in dict.fromkeys(used))
        separator = "\n\n" if paragraph.text.rstrip().endswith("```") else " "
        paragraphs.append(f"{paragraph.text.rstrip()}{separator}{marks}")
    if not paragraphs:
        return None
    citations = [
        _describe(number, sources[source - 1], start_line, end_line)
        for (source, start_line, end_line), number in numbers.items()
    ]
    return CheckedAnswer("\n\n".join(paragraphs), citations)


def _is_valid(citation: SourceCitation, sources: Sequence[RetrievedChunk]) -> bool:
    if not 1 <= citation.source <= len(sources):
        return False
    source = sources[citation.source - 1]
    return (
        source.start_line <= citation.start_line <= citation.end_line <= source.end_line
    )


def _describe(
    number: int, source: RetrievedChunk, start_line: int, end_line: int
) -> dict[str, Any]:
    # The link names the exact commit, so it stays correct when the code changes.
    url = (
        f"https://github.com/{source.repository}/blob/{source.commit_sha}/"
        f"{quote(source.path)}#L{start_line}-L{end_line}"
    )
    return {
        "number": number,
        "path": source.path,
        "symbol": source.symbol,
        "start_line": start_line,
        "end_line": end_line,
        "commit_sha": source.commit_sha,
        "url": url,
    }


async def list_conversations(
    session: AsyncSession, user_id: int, repository_id: int
) -> list[Conversation]:
    """Return the user's conversations about a repository, newest first."""
    rows = await session.scalars(
        select(Conversation)
        .where(
            Conversation.user_id == user_id,
            Conversation.repository_id == repository_id,
        )
        .order_by(Conversation.updated_at.desc(), Conversation.id.desc())
    )
    return list(rows)


async def get_conversation(
    session: AsyncSession, user_id: int, repository_id: int, conversation_id: int
) -> Conversation:
    """Return a conversation if it is this user's and about this repository."""
    conversation = await session.scalar(
        select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.user_id == user_id,
            Conversation.repository_id == repository_id,
        )
    )
    if conversation is None:
        raise ConversationNotFoundError
    return conversation


async def list_messages(session: AsyncSession, conversation_id: int) -> list[Message]:
    """Return a conversation's messages in order."""
    rows = await session.scalars(
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .order_by(Message.id)
    )
    return list(rows)


async def delete_conversation(
    session: AsyncSession, user_id: int, repository_id: int, conversation_id: int
) -> None:
    """Delete a conversation and its messages."""
    conversation = await get_conversation(
        session, user_id, repository_id, conversation_id
    )
    await session.delete(conversation)
    await session.commit()


async def _recent_turns(session: AsyncSession, conversation_id: int) -> list[Turn]:
    rows = await session.scalars(
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .order_by(Message.id.desc())
        .limit(HISTORY_MESSAGES)
    )
    return _shorten_turns(
        [Turn(row.role.value, row.content) for row in reversed(rows.all())]
    )


def _shorten_turns(turns: Sequence[Turn]) -> list[Turn]:
    return [
        Turn(turn.role, _shorten(turn.content, HISTORY_MESSAGE_CHARACTERS))
        for turn in turns[-HISTORY_MESSAGES:]
    ]


def _search_text(question: str, history: Sequence[Turn]) -> str:
    """Put the earlier questions in front of this one.

    A follow-up such as "what if it fails?" may only make sense together with the
    first question, not just with the one before it.
    """
    earlier = [turn.content for turn in history if turn.role == MessageRole.USER]
    return "\n".join([*earlier, question])


def _shorten(text: str, length: int) -> str:
    return text if len(text) <= length else text[: length - 1] + "…"


async def _save(
    session: AsyncSession,
    user_id: int,
    repository_id: int,
    conversation_id: int | None,
    question: str,
    checked: CheckedAnswer | None,
) -> Message:
    """Save the question and answer together, and return the answer."""
    # Writing the answer took a while. The user may have disconnected meanwhile.
    # The lock keeps the access row in place until the answer is saved.
    access = await session.scalar(
        select(RepoAccess)
        .where(RepoAccess.user_id == user_id, RepoAccess.repository_id == repository_id)
        .with_for_update(read=True)
    )
    if access is None:
        raise RepositoryNotFoundError
    if conversation_id is None:
        title = _shorten(" ".join(question.split()), TITLE_CHARACTERS)
        conversation = Conversation(
            user_id=user_id, repository_id=repository_id, title=title
        )
        session.add(conversation)
    else:
        conversation = await get_conversation(
            session, user_id, repository_id, conversation_id
        )
        conversation.updated_at = func.now()
    await session.flush()
    session.add(
        Message(
            conversation_id=conversation.id, role=MessageRole.USER, content=question
        )
    )
    # Separately, because the order of the IDs is the order of the conversation.
    await session.flush()
    answer = Message(
        conversation_id=conversation.id,
        role=MessageRole.ASSISTANT,
        content=checked.text if checked else NOT_FOUND_ANSWER,
        citations=checked.citations if checked else [],
    )
    session.add(answer)
    await session.commit()
    return answer
