"""Turns errors from the services into HTTP responses."""

import logging

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from app.services.github import GitHubAuthError, GitHubError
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


def add_error_handlers(app: FastAPI) -> None:
    """Register the handlers. The most specific matching class is used."""
    app.add_exception_handler(GitHubAuthError, _github_auth)
    app.add_exception_handler(GitHubError, _github)
    app.add_exception_handler(RepositoryNotFoundError, _repository_not_found)
