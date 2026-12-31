"""The indexing worker, a separate process from the API.

Run it from backend/ with:
    uv run python -m app.worker          # keep waiting for jobs
    uv run python -m app.worker --once   # stop when there are none left
"""

import argparse
import asyncio
import logging
import signal

import httpx2 as httpx
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import Settings
from app.core.database import create_engine, create_session_factory
from app.main import HTTP_TIMEOUT_SECONDS, create_github_login
from app.services.embeddings import VoyageEmbedder
from app.services.indexing import Indexer

POLL_SECONDS = 5
EMBEDDING_TIMEOUT_SECONDS = 60

logger = logging.getLogger(__name__)


async def work(settings: Settings, *, once: bool) -> None:
    """Run jobs until stopped, or until there are none left if once is set."""
    engine = create_engine(settings)
    try:
        async with (
            httpx.AsyncClient(
                timeout=HTTP_TIMEOUT_SECONDS, follow_redirects=True
            ) as http,
            httpx.AsyncClient(timeout=EMBEDDING_TIMEOUT_SECONDS) as embedding_http,
        ):
            login = create_github_login(settings, http)
            if login is None or settings.voyage_api_key is None:
                raise SystemExit(
                    "The worker needs the GitHub settings, TOKEN_ENCRYPTION_KEY and "
                    "VOYAGE_API_KEY in .env. See .env.example."
                )
            indexer = Indexer(
                create_session_factory(engine),
                login.client,
                login.cipher,
                VoyageEmbedder(embedding_http, settings.voyage_api_key),
            )
            logger.info("Worker is ready")
            while True:
                try:
                    found = await indexer.run_next()
                except SQLAlchemyError as error:
                    # A lost connection should not stop the worker for good.
                    logger.error("Database problem: %s", type(error).__name__)
                    if once:
                        raise SystemExit(1) from None
                    found = False
                if not found:
                    if once:
                        return
                    await asyncio.sleep(POLL_SECONDS)
    finally:
        await engine.dispose()


async def main() -> None:
    parser = argparse.ArgumentParser(description="Run indexing jobs.")
    parser.add_argument("--once", action="store_true", help="stop when idle")
    once = parser.parse_args().once

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    # These log full addresses, and GitHub's download links contain a token.
    for name in ("httpx2", "httpcore2"):
        logging.getLogger(name).setLevel(logging.WARNING)

    task = asyncio.create_task(work(Settings(), once=once))
    # Stop cleanly on Ctrl+C or a stop request, giving an unfinished job back.
    for stop_signal in (signal.SIGINT, signal.SIGTERM):
        asyncio.get_running_loop().add_signal_handler(stop_signal, task.cancel)
    try:
        await task
    except asyncio.CancelledError:
        logger.info("Worker stopped")


if __name__ == "__main__":
    asyncio.run(main())
