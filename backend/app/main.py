"""Creates the FastAPI application."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx2 as httpx
from anthropic import AsyncAnthropic
from fastapi import FastAPI

from app.api import auth, health, indexing, questions, repositories
from app.api.dependencies import GitHubLogin
from app.api.errors import add_error_handlers
from app.core.config import Settings
from app.core.database import create_engine, create_session_factory
from app.core.logging import protect_access_log
from app.core.security import TokenCipher
from app.services.answer_model import ClaudeAnswerModel
from app.services.embeddings import VoyageEmbedder
from app.services.github import GitHubClient
from app.services.questions import QuestionService

HTTP_TIMEOUT_SECONDS = 15
ANSWER_TIMEOUT_SECONDS = 120


def create_github_login(
    settings: Settings, http: httpx.AsyncClient
) -> GitHubLogin | None:
    """Return what GitHub login needs, or None if it is not configured."""
    if not (
        settings.github_client_id
        and settings.github_client_secret
        and settings.token_encryption_key
    ):
        return None
    return GitHubLogin(
        client=GitHubClient(
            http,
            settings.github_client_id,
            settings.github_client_secret,
            settings.github_callback_url,
        ),
        cipher=TokenCipher(settings.token_encryption_key),
    )


def create_question_service(
    settings: Settings, http: httpx.AsyncClient, claude: AsyncAnthropic | None
) -> QuestionService | None:
    """Return what answering needs, or None if it is not configured."""
    if settings.voyage_api_key is None or claude is None:
        return None
    return QuestionService(
        # Fewer tries than for indexing, because someone is waiting.
        VoyageEmbedder(http, settings.voyage_api_key, max_tries=2),
        ClaudeAnswerModel(claude),
    )


def create_claude(settings: Settings) -> AsyncAnthropic | None:
    """Return a Claude client that uses the key from our own settings."""
    if settings.anthropic_api_key is None:
        return None
    return AsyncAnthropic(
        api_key=settings.anthropic_api_key.get_secret_value(),
        timeout=ANSWER_TIMEOUT_SECONDS,
    )


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the application.

    Uvicorn calls this with no arguments, which loads settings from the
    environment and stops startup if they are invalid. Tests pass their own.
    """
    if settings is None:
        settings = Settings()
    protect_access_log()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        """Open shared connections at startup and close them at shutdown."""
        engine = create_engine(settings)
        app.state.engine = engine
        app.state.session_factory = create_session_factory(engine)
        claude = create_claude(settings)
        try:
            async with httpx.AsyncClient(
                timeout=HTTP_TIMEOUT_SECONDS, follow_redirects=True
            ) as http:
                app.state.github_login = create_github_login(settings, http)
                app.state.question_service = create_question_service(
                    settings, http, claude
                )
                yield
        finally:
            if claude is not None:
                await claude.close()
            await engine.dispose()

    # The interactive docs describe the whole API, so production hides them.
    show_docs = settings.app_env != "production"
    app = FastAPI(
        title="Codebase Assistant",
        openapi_url="/openapi.json" if show_docs else None,
        lifespan=lifespan,
    )
    app.state.settings = settings
    add_error_handlers(app)
    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(repositories.router)
    app.include_router(indexing.router)
    app.include_router(questions.router)
    return app
