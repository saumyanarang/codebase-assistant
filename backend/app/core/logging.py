"""Keeps private values out of the access log."""

import logging


class HideQueryStrings(logging.Filter):
    """Remove everything after "?" from the paths Uvicorn logs.

    GitHub's login callback carries a one-time code in the query string.
    """

    def filter(self, record: logging.LogRecord) -> bool:
        # Uvicorn passes (client address, method, path, HTTP version, status).
        if isinstance(record.args, tuple) and len(record.args) == 5:
            client, method, path, version, status = record.args
            path = str(path).partition("?")[0]
            record.args = (client, method, path, version, status)
        return True


def protect_access_log() -> None:
    """Install the filter once, however many apps are created."""
    logger = logging.getLogger("uvicorn.access")
    if not any(isinstance(item, HideQueryStrings) for item in logger.filters):
        logger.addFilter(HideQueryStrings())
