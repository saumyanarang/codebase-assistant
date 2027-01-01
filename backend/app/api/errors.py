"""Turns errors from the services into HTTP responses."""

import logging

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from app.services.answer_model import AnswerError, AnswerLimitError
from app.services.demo import DemoUnavailableError
from app.services.embeddings import EmbeddingError, EmbeddingLimitError
from app.services.github import GitHubAuthError, GitHubError
from app.services.limits import DailyLimitError
from app.services.questions import ConversationNotFoundError, NotIndexedError
from app.services.repositories import RepositoryNotFoundError

logger = logging.getLogger(__name__)


def _answer(code: int, detail: str) -> JSONResponse:
    return JSONResponse({"detail": detail}, status_code=code)


async def _github_auth(request: Request, error: Exception) -> JSONResponse:
    return _answer(
        status.HTTP_401_UNAUTHORIZED, "GitHub access has ended. Sign in again."
    )


async def _github(request: Request, error: Exception) -> JSONResponse:
    logger.warning("GitHub request failed: %s", error)
    return _answer(status.HTTP_502_BAD_GATEWAY, "GitHub is not available right now")


async def _repository_not_found(request: Request, error: Exception) -> JSONResponse:
    return _answer(status.HTTP_404_NOT_FOUND, "Repository not found")


async def _conversation_not_found(request: Request, error: Exception) -> JSONResponse:
    return _answer(status.HTTP_404_NOT_FOUND, "Conversation not found")


async def _not_indexed(request: Request, error: Exception) -> JSONResponse:
    return _answer(status.HTTP_409_CONFLICT, "Index the repository first")


async def _demo_unavailable(request: Request, error: Exception) -> JSONResponse:
    return _answer(
        status.HTTP_503_SERVICE_UNAVAILABLE,
        "Live questions are not available right now",
    )


async def _answering(request: Request, error: Exception) -> JSONResponse:
    logger.error("Answering failed: %s", error)
    return _answer(status.HTTP_502_BAD_GATEWAY, "Answering is not available right now")


async def _answer_limit(
    request: Request, error: AnswerLimitError | EmbeddingLimitError
) -> JSONResponse:
    response = _answer(
        status.HTTP_429_TOO_MANY_REQUESTS,
        "The free limit for answers is reached. Try again later.",
    )
    if error.retry_after is not None:
        response.headers["Retry-After"] = str(error.retry_after)
    return response


async def _daily_limit(request: Request, error: DailyLimitError) -> JSONResponse:
    response = _answer(status.HTTP_429_TOO_MANY_REQUESTS, str(error))
    response.headers["Retry-After"] = str(error.retry_after)
    return response


def add_error_handlers(app: FastAPI) -> None:
    """Register the handlers. The most specific matching class is used."""
    app.add_exception_handler(GitHubAuthError, _github_auth)
    app.add_exception_handler(GitHubError, _github)
    app.add_exception_handler(RepositoryNotFoundError, _repository_not_found)
    app.add_exception_handler(ConversationNotFoundError, _conversation_not_found)
    app.add_exception_handler(NotIndexedError, _not_indexed)
    app.add_exception_handler(DemoUnavailableError, _demo_unavailable)
    app.add_exception_handler(EmbeddingError, _answering)
    app.add_exception_handler(AnswerError, _answering)
    app.add_exception_handler(DailyLimitError, _daily_limit)
    app.add_exception_handler(AnswerLimitError, _answer_limit)
    app.add_exception_handler(EmbeddingLimitError, _answer_limit)
