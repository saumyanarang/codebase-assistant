"""Stops database tests from running against the application's own database."""

from collections.abc import Iterable

from sqlalchemy.engine import URL, make_url


def _identity(url: URL) -> tuple[str, int, str | None]:
    """Return what decides which database a URL reaches: host, port and name."""
    # Neon serves the same database from a direct and a "-pooler" host.
    host = (url.host or "").lower().replace("-pooler", "")
    return host, url.port or 5432, url.database


def require_separate_database(test_url: str | None, app_urls: Iterable[str]) -> str:
    """Return test_url, or raise if it is missing or is an application database.

    Error messages never include the URLs, because they contain passwords.
    """
    if not test_url:
        raise RuntimeError("TEST_DATABASE_URL is not set")

    test_identity = _identity(make_url(test_url))
    if any(_identity(make_url(url)) == test_identity for url in app_urls):
        raise RuntimeError(
            "TEST_DATABASE_URL points to the same database as DATABASE_URL"
        )
    return test_url
