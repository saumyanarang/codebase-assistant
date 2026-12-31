"""Runs migrations. Alembic executes this file for every command."""

import asyncio
import logging

from alembic import context
from sqlalchemy import Connection

from app.core.config import Settings
from app.core.database import create_engine
from app.models import Base

logging.basicConfig(format="%(levelname)s [%(name)s] %(message)s")
logging.getLogger("alembic").setLevel(logging.INFO)


def run_migrations(connection: Connection) -> None:
    """Run the requested migrations over an open connection."""
    context.configure(connection=connection, target_metadata=Base.metadata)
    # PostgreSQL can undo schema changes, so a failed run leaves nothing behind.
    with context.begin_transaction():
        context.run_migrations()


async def connect_and_run() -> None:
    """Connect with the application's async engine and run the migrations."""
    # Tests pass their own settings. The command line uses DATABASE_URL.
    settings = context.config.attributes.get("settings") or Settings()
    engine = create_engine(settings)
    try:
        async with engine.connect() as connection:
            # Alembic itself is synchronous. run_sync bridges the two.
            await connection.run_sync(run_migrations)
    finally:
        await engine.dispose()


def print_sql() -> None:
    """Print the SQL instead of running it (alembic upgrade head --sql)."""
    context.configure(
        dialect_name="postgresql", target_metadata=Base.metadata, literal_binds=True
    )
    with context.begin_transaction():
        context.run_migrations()


if context.is_offline_mode():
    print_sql()
else:
    asyncio.run(connect_and_run())
