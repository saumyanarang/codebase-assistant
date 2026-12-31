"""Health endpoint."""

from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    """Body returned by GET /health."""

    status: Literal["ok"]


@router.get("/health")
def get_health() -> HealthResponse:
    """Report that the process is running. Does not check any dependencies."""
    return HealthResponse(status="ok")
