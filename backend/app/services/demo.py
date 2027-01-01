"""Lets visitors ask about one public repository, within strict daily limits."""

import hashlib
import hmac
from ipaddress import IPv6Address, ip_address

from pydantic import SecretStr
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import DemoQuestion, Repository
from app.services.limits import PERIOD, DailyLimitError, seconds_until_allowed

# Any fixed number works. Whoever holds this lock is the only one counting.
LIMIT_LOCK = 481516


class DemoUnavailableError(Exception):
    """No public, indexed repository is set up for visitors."""


async def find_demo_repository(
    session: AsyncSession, github_id: int | None
) -> Repository:
    """Return the repository that visitors may ask about."""
    repository = None
    if github_id is not None:
        repository = await session.scalar(
            select(Repository).where(
                Repository.github_id == github_id,
                Repository.is_private.is_(False),
                Repository.indexed_commit_sha.is_not(None),
            )
        )
    if repository is None:
        raise DemoUnavailableError
    return repository


def hash_visitor(address: str, key: SecretStr) -> str:
    """Turn a network address into something that only serves for counting.

    There are few enough addresses to try them all, so a plain hash could be
    reversed. This one cannot be without the key.
    """
    try:
        ip = ip_address(address)
    except ValueError:
        pass
    else:
        if isinstance(ip, IPv6Address):
            # One household gets a whole /64 network, so count that as one visitor.
            address = str(IPv6Address(int(ip) >> 64 << 64))
    message = f"demo-visitor:{address}".encode()
    return hmac.new(
        key.get_secret_value().encode(), message, hashlib.sha256
    ).hexdigest()


async def use_question(
    session: AsyncSession, visitor: str, *, visitor_limit: int, total_limit: int
) -> None:
    """Count one question, or raise DailyLimitError if there are none left.

    It is counted before it is answered. Failed attempts use the API keys' limits
    too, and many requests at once must not all pass.
    """
    await session.execute(select(func.pg_advisory_xact_lock(LIMIT_LOCK)))
    await session.execute(
        delete(DemoQuestion).where(DemoQuestion.created_at <= func.now() - PERIOD)
    )
    usage = select(func.count(), func.min(DemoQuestion.created_at))
    used, oldest = (
        await session.execute(usage.where(DemoQuestion.visitor == visitor))
    ).one()
    if used >= visitor_limit:
        raise DailyLimitError(
            seconds_until_allowed(oldest),
            "The live questions for your network are used up for today. "
            "The saved answers still work.",
        )
    used, oldest = (await session.execute(usage)).one()
    if used >= total_limit:
        raise DailyLimitError(
            seconds_until_allowed(oldest),
            "Visitors have used all live questions for today. "
            "The saved answers still work.",
        )
    session.add(DemoQuestion(visitor=visitor))
    # Also lets the next visitor in.
    await session.commit()
