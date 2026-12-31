"""Database engine and per-request sessions."""

from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import Settings

CONNECT_TIMEOUT_SECONDS = 10


def create_engine(settings: Settings) -> AsyncEngine:
    """Create the engine and its connection pool. Does not connect yet."""
    return create_async_engine(
        settings.database_url.get_secret_value(),
        # Neon closes idle connections, so test each one before reusing it.
        pool_pre_ping=True,
        # Keep query values, which may be private, out of errors and logs.
        hide_parameters=True,
        connect_args={"connect_timeout": CONNECT_TIMEOUT_SECONDS},
    )


def create_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    """Create the factory that makes one new session per request."""
    # By default, objects reload from the database when read after a commit.
    # Async code cannot do that implicitly, so keep the loaded values instead.
    return async_sessionmaker(engine, expire_on_commit=False)


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    """Give one request its own session, and close it even if the request fails.

    Closing rolls back anything uncommitted and returns the connection to the
    pool. Code that changes data must commit explicitly.
    """
    async with request.app.state.session_factory() as session:
        yield session


SessionDep = Annotated[AsyncSession, Depends(get_session)]


async def ping(session: AsyncSession) -> None:
    """Run a trivial query. Raises SQLAlchemyError if the database is unusable."""
    await session.execute(text("SELECT 1"))
