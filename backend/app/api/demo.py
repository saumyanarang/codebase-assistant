"""Questions from visitors who have not signed in."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field, StringConstraints

from app.api.dependencies import SettingsDep
from app.api.questions import CitationResponse, get_question_service
from app.core.config import Settings
from app.core.database import SessionDep
from app.services.answer_model import Turn
from app.services.demo import (
    DemoUnavailableError,
    find_demo_repository,
    hash_visitor,
    use_question,
)
from app.services.questions import (
    HISTORY_MESSAGES,
    NOT_FOUND_ANSWER,
    QuestionService,
)

router = APIRouter(prefix="/demo", tags=["demo"])


class DemoTurn(BaseModel):
    """An earlier message, which only the visitor's browser remembers."""

    role: Literal["user", "assistant"]
    content: str = Field(max_length=20_000)


class DemoQuestionRequest(BaseModel):
    """A question. Shorter than a user's, because the limits are shared."""

    question: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)
    ]
    # The end of the conversation so far, oldest first.
    history: list[DemoTurn] = Field(default=[], max_length=HISTORY_MESSAGES)


class DemoAnswerResponse(BaseModel):
    """An answer that is not saved. Without citations, there was no evidence."""

    content: str
    citations: list[CitationResponse]


def _visitor_address(request: Request, settings: Settings) -> str:
    # Vercel sets this header itself, replacing whatever the visitor sent. Elsewhere
    # anyone could make it up.
    if settings.app_env == "production":
        forwarded = request.headers.get("x-real-ip")
        if forwarded:
            return forwarded
    return request.client.host if request.client else "unknown"


@router.post("/questions")
async def ask(
    body: DemoQuestionRequest,
    request: Request,
    session: SessionDep,
    settings: SettingsDep,
    questions: Annotated[QuestionService, Depends(get_question_service)],
) -> DemoAnswerResponse:
    """Answer a visitor's question about the demo repository."""
    if settings.token_encryption_key is None:
        raise DemoUnavailableError
    repository = await find_demo_repository(session, settings.demo_repository_id)
    await use_question(
        session,
        hash_visitor(
            _visitor_address(request, settings), settings.token_encryption_key
        ),
        visitor_limit=settings.demo_visitor_limit,
        total_limit=settings.demo_daily_limit,
    )
    checked = await questions.answer_visitor(
        session,
        repository_id=repository.id,
        question=body.question,
        history=[Turn(turn.role, turn.content) for turn in body.history],
    )
    if checked is None:
        return DemoAnswerResponse(content=NOT_FOUND_ANSWER, citations=[])
    return DemoAnswerResponse.model_validate(
        {"content": checked.text, "citations": checked.citations}
    )
