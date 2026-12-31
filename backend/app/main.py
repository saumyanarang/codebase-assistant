"""Creates the FastAPI application."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api import health
from app.core.config import Settings
from app.core.database import create_engine, create_session_factory


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the application.

    Uvicorn calls this with no arguments, which loads settings from the
    environment and stops startup if they are invalid. Tests pass their own.
    """
    if settings is None:
        settings = Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        """Create one engine at startup and close its connections at shutdown."""
        engine = create_engine(settings)
        app.state.engine = engine
        app.state.session_factory = create_session_factory(engine)
        try:
            yield
        finally:
            await engine.dispose()

    # The interactive docs describe the whole API, so production hides them.
    show_docs = settings.app_env != "production"
    app = FastAPI(
        title="Codebase Assistant",
        openapi_url="/openapi.json" if show_docs else None,
        lifespan=lifespan,
    )
    app.include_router(health.router)
    return app
