"""Health endpoints."""

import logging
from typing import Literal

from fastapi import APIRouter, Response, status
from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError

from app.core.database import SessionDep, ping

logger = logging.getLogger(__name__)

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    """Body returned by GET /health."""

    status: Literal["ok"]


class ReadinessResponse(BaseModel):
    """Body returned by GET /health/ready."""

    status: Literal["ok", "unavailable"]


@router.get("/health")
def get_health() -> HealthResponse:
    """Report that the process is running. Does not check any dependencies."""
    return HealthResponse(status="ok")


@router.get(
    "/health/ready",
    responses={status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ReadinessResponse}},
)
async def get_readiness(session: SessionDep, response: Response) -> ReadinessResponse:
    """Report whether the API can serve requests that need the database."""
    try:
        await ping(session)
    except SQLAlchemyError as error:
        # The full error can include the host and username, so log only its type.
        logger.error("Database readiness check failed: %s", type(error).__name__)
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return ReadinessResponse(status="unavailable")
    return ReadinessResponse(status="ok")
