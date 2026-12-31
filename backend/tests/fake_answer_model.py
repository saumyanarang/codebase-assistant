"""Writes answers without an AI model."""

from collections.abc import Sequence

from app.services.answer_model import ModelAnswer, Paragraph, SourceCitation, Turn
from app.services.retrieval import RetrievedChunk


class FakeAnswerModel:
    """Cites the whole first source, unless a test sets another reply."""

    def __init__(self) -> None:
        self.reply: ModelAnswer | None = None
        self.error: Exception | None = None
        self.calls: list[tuple[str, list[RetrievedChunk], list[Turn]]] = []

    async def answer(
        self, question: str, sources: Sequence[RetrievedChunk], history: Sequence[Turn]
    ) -> ModelAnswer:
        self.calls.append((question, list(sources), list(history)))
        if self.error is not None:
            raise self.error
        if self.reply is not None:
            return self.reply
        first = sources[0]
        citation = SourceCitation(
            source=1, start_line=first.start_line, end_line=first.end_line
        )
        return ModelAnswer(
            answerable=True,
            paragraphs=[Paragraph(text="It does this.", citations=[citation])],
        )
