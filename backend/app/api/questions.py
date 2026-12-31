"""Asking questions and reading earlier conversations."""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.api.dependencies import CurrentUser, SettingsDep
from app.api.repositories import AccessibleRepository
from app.core.database import SessionDep
from app.models import Message, MessageRole
from app.services import questions as service
from app.services.limits import check_question_limit
from app.services.questions import QuestionService

router = APIRouter(prefix="/repositories/{repository_id}", tags=["questions"])


class AskRequest(BaseModel):
    """A question, optionally continuing a conversation."""

    question: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)
    ]
    conversation_id: int | None = Field(default=None, gt=0, lt=2**63)


class CitationResponse(BaseModel):
    """The lines that support part of an answer, marked [number] in its text."""

    number: int
    path: str
    symbol: str | None
    start_line: int
    end_line: int
    commit_sha: str
    url: str


class MessageResponse(BaseModel):
    """A question or an answer."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    conversation_id: int
    role: MessageRole
    content: str
    citations: list[CitationResponse]
    created_at: datetime


class AnswerResponse(MessageResponse):
    """An answer. When answered is false, the code did not contain enough evidence."""

    answered: bool


class ConversationResponse(BaseModel):
    """A conversation without its messages."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    created_at: datetime
    updated_at: datetime


class ConversationDetails(ConversationResponse):
    """A conversation with its messages."""

    messages: list[MessageResponse]


def get_question_service(request: Request) -> QuestionService:
    configured: QuestionService | None = request.app.state.question_service
    if configured is None:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Answering is not configured"
        )
    return configured


def _answer(message: Message) -> AnswerResponse:
    fields = MessageResponse.model_validate(message).model_dump()
    # Every real answer has a citation, so having none means it was not answered.
    return AnswerResponse(**fields, answered=bool(message.citations))


@router.post("/questions")
async def ask(
    body: AskRequest,
    repository: AccessibleRepository,
    user: CurrentUser,
    session: SessionDep,
    settings: SettingsDep,
    questions: Annotated[QuestionService, Depends(get_question_service)],
) -> AnswerResponse:
    """Answer a question about the repository, with citations."""
    await check_question_limit(session, user.id, settings.daily_question_limit)
    message = await questions.ask(
        session,
        user_id=user.id,
        repository=repository,
        question=body.question,
        conversation_id=body.conversation_id,
    )
    return _answer(message)


@router.get("/conversations")
async def list_conversations(
    repository: AccessibleRepository, user: CurrentUser, session: SessionDep
) -> list[ConversationResponse]:
    """List the user's conversations about the repository, newest first."""
    rows = await service.list_conversations(session, user.id, repository.id)
    return [ConversationResponse.model_validate(row) for row in rows]


@router.get("/conversations/{conversation_id}")
async def get_conversation(
    conversation_id: int,
    repository: AccessibleRepository,
    user: CurrentUser,
    session: SessionDep,
) -> ConversationDetails:
    """Return a conversation with its messages."""
    conversation = await service.get_conversation(
        session, user.id, repository.id, conversation_id
    )
    messages = await service.list_messages(session, conversation.id)
    return ConversationDetails(
        **ConversationResponse.model_validate(conversation).model_dump(),
        messages=[MessageResponse.model_validate(message) for message in messages],
    )


@router.delete(
    "/conversations/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT
)
async def delete_conversation(
    conversation_id: int,
    repository: AccessibleRepository,
    user: CurrentUser,
    session: SessionDep,
) -> None:
    """Delete a conversation."""
    await service.delete_conversation(session, user.id, repository.id, conversation_id)
