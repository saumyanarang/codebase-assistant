"""Creates the FastAPI application."""

from fastapi import FastAPI

from app.api import health
from app.core.config import Settings


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the application.

    Uvicorn calls this with no arguments, which loads settings from the
    environment and stops startup if they are invalid. Tests pass their own.
    """
    if settings is None:
        settings = Settings()

    # The interactive docs describe the whole API, so production hides them.
    show_docs = settings.app_env != "production"
    app = FastAPI(
        title="Codebase Assistant",
        openapi_url="/openapi.json" if show_docs else None,
    )
    app.include_router(health.router)
    return app
