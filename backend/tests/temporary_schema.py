"""Gives each test process its own private set of tables."""

import secrets
from collections.abc import Iterator
from contextlib import contextmanager

import psycopg
from psycopg import sql
from sqlalchemy.engine import make_url

# Any fixed number works. It stops parallel processes creating pgvector at once.
EXTENSION_LOCK = 726354


@contextmanager
def temporary_schema(test_url: str) -> Iterator[str]:
    """Create a schema, yield a URL whose tables live in it, then drop it.

    A PostgreSQL schema is a namespace for tables. Parallel test processes each
    use their own, so they cannot see or disturb one another's data.
    """
    name = f"test_{secrets.token_hex(8)}"
    plain_url = make_url(test_url).set(drivername="postgresql")
    connect_to = plain_url.render_as_string(hide_password=False)
    schema = sql.Identifier(name)

    with psycopg.connect(connect_to, autocommit=True) as connection:
        connection.execute("SELECT pg_advisory_lock(%s)", [EXTENSION_LOCK])
        # Extensions are shared by the whole database, so this one is kept.
        connection.execute("CREATE EXTENSION IF NOT EXISTS vector SCHEMA public")
        connection.execute("SELECT pg_advisory_unlock(%s)", [EXTENSION_LOCK])
        connection.execute(sql.SQL("CREATE SCHEMA {}").format(schema))
    try:
        url = make_url(test_url).update_query_dict(
            {"options": f"-csearch_path={name},public"}
        )
        yield url.render_as_string(hide_password=False)
    finally:
        with psycopg.connect(connect_to, autocommit=True) as connection:
            connection.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(schema))
