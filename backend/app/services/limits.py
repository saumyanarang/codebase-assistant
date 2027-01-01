"""Daily limits per user, counted from what is already saved.

They protect the free allowances of our API keys, which all users share.
"""

import math
from datetime import UTC, datetime, timedelta

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Conversation, IndexJob, Message, MessageRole

PERIOD = timedelta(days=1)


class DailyLimitError(Exception):
    """This was done as often as allowed for now."""

    def __init__(
        self,
        retry_after: int,
        message: str = "You have reached the daily limit. Try again later.",
    ) -> None:
        # Shown to the user.
        super().__init__(message)
        self.retry_after = retry_after


async def check_question_limit(session: AsyncSession, user_id: int, limit: int) -> None:
    """Raise DailyLimitError if the user has asked too many questions."""
    await _check(
        session,
        select(func.count(), func.min(Message.created_at))
        .join(Conversation, Conversation.id == Message.conversation_id)
        .where(
            Conversation.user_id == user_id,
            Message.role == MessageRole.USER,
            Message.created_at > func.now() - PERIOD,
        ),
        limit,
    )


async def check_index_limit(session: AsyncSession, user_id: int, limit: int) -> None:
    """Raise DailyLimitError if the user has started too many indexing jobs."""
    await _check(
        session,
        select(func.count(), func.min(IndexJob.created_at)).where(
            IndexJob.requested_by_id == user_id,
            IndexJob.created_at > func.now() - PERIOD,
        ),
        limit,
    )


async def _check(
    session: AsyncSession, usage: Select[tuple[int, datetime | None]], limit: int
) -> None:
    used, oldest = (await session.execute(usage)).one()
    if used >= limit:
        raise DailyLimitError(seconds_until_allowed(oldest))


def seconds_until_allowed(oldest: datetime | None) -> int:
    """Return how long to wait until the oldest use no longer counts."""
    wait = PERIOD if oldest is None else oldest + PERIOD - datetime.now(UTC)
    return max(1, math.ceil(wait.total_seconds()))
