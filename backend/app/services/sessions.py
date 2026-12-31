"""Signed-in browser sessions."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_token, new_token
from app.models import User, UserSession

SESSION_LIFETIME = timedelta(days=7)


async def start_session(session: AsyncSession, user: User) -> str:
    """Create a session and return the value for the cookie. Does not commit."""
    # A convenient moment to clear this user's old rows.
    await session.execute(
        delete(UserSession).where(
            UserSession.user_id == user.id, UserSession.expires_at <= func.now()
        )
    )
    token = new_token()
    session.add(
        UserSession(
            token_hash=hash_token(token),
            user_id=user.id,
            expires_at=datetime.now(UTC) + SESSION_LIFETIME,
        )
    )
    return token


async def find_user(session: AsyncSession, token: str) -> User | None:
    """Return the user whose unexpired session this cookie value belongs to."""
    return await session.scalar(
        select(User)
        .join(UserSession, UserSession.user_id == User.id)
        .where(
            UserSession.token_hash == hash_token(token),
            UserSession.expires_at > func.now(),
        )
    )


async def end_session(session: AsyncSession, token: str) -> None:
    """Sign out the browser that holds this cookie value. Does not commit."""
    await session.execute(
        delete(UserSession).where(UserSession.token_hash == hash_token(token))
    )
