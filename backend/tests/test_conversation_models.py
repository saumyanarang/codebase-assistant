"""Tests for the rules the database enforces on conversations and messages."""

import pytest
from factories import make_repository, make_user
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import Conversation, Message, MessageRole, Repository, User

pytestmark = pytest.mark.anyio

CITATION = {"path": "app.py", "start_line": 1, "end_line": 2}


@pytest.fixture
async def conversation(db_session: AsyncSession) -> Conversation:
    user, repository = make_user(), make_repository()
    db_session.add_all([user, repository])
    await db_session.flush()
    conversation = Conversation(
        user_id=user.id, repository_id=repository.id, title="How does it work?"
    )
    db_session.add(conversation)
    await db_session.commit()
    return conversation


def make_message(conversation: Conversation, role: MessageRole, **values) -> Message:
    return Message(conversation_id=conversation.id, role=role, content="text", **values)


async def test_messages_are_loaded_in_order_with_their_citations(
    db_session: AsyncSession, conversation: Conversation
) -> None:
    for role, values in [
        (MessageRole.USER, {}),
        (MessageRole.ASSISTANT, {"citations": [CITATION]}),
        (MessageRole.USER, {}),
    ]:
        db_session.add(make_message(conversation, role, **values))
        await db_session.flush()
    db_session.expunge_all()

    loaded = await db_session.scalar(
        select(Conversation).options(selectinload(Conversation.messages))
    )

    assert [m.role.value for m in loaded.messages] == ["user", "assistant", "user"]
    assert [m.citations for m in loaded.messages] == [[], [CITATION], []]


@pytest.mark.parametrize(
    ("role", "citations", "constraint"),
    [
        (MessageRole.USER, [CITATION], "only_answers_have_citations"),
        (MessageRole.ASSISTANT, {"not": "a list"}, "citations_is_array"),
    ],
)
async def test_invalid_citations_are_rejected(
    db_session: AsyncSession,
    conversation: Conversation,
    role: MessageRole,
    citations: object,
    constraint: str,
) -> None:
    db_session.add(make_message(conversation, role, citations=citations))

    with pytest.raises(IntegrityError, match=constraint):
        await db_session.flush()


@pytest.mark.parametrize("owner", [User, Repository])
async def test_conversations_are_deleted_with_their_user_or_repository(
    db_session: AsyncSession, conversation: Conversation, owner: type
) -> None:
    db_session.add(make_message(conversation, MessageRole.USER))
    await db_session.commit()

    await db_session.delete(await db_session.scalar(select(owner)))
    await db_session.commit()

    for model in (Conversation, Message):
        count = await db_session.scalar(select(func.count()).select_from(model))
        assert count == 0, model
