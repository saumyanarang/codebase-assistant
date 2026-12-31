"""Tests for the Voyage AI client."""

import json

import httpx2 as httpx
import pytest
from pydantic import SecretStr

from app.services.embeddings import (
    EMBEDDING_DIMENSIONS,
    MAX_TRIES,
    EmbeddingConfigurationError,
    EmbeddingError,
    VoyageEmbedder,
)

pytestmark = pytest.mark.anyio


class FakeVoyage:
    """Answers with the queued statuses, then successfully."""

    def __init__(self, *statuses: int) -> None:
        self.statuses = list(statuses)
        self.bodies: list[dict] = []
        self.waits: list[float] = []
        self.dimensions = EMBEDDING_DIMENSIONS

    def answer(self, request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"] == "Bearer test-key"
        if self.statuses:
            return httpx.Response(self.statuses.pop(0), text="private detail")
        body = json.loads(request.content)
        self.bodies.append(body)
        data = [
            {"index": n, "embedding": [float(len(text))] * self.dimensions}
            for n, text in enumerate(body["input"])
        ]
        # The order is not promised, so give the worst one.
        return httpx.Response(200, json={"data": data[::-1]})

    async def sleep(self, seconds: float) -> None:
        self.waits.append(seconds)

    def embedder(self) -> VoyageEmbedder:
        http = httpx.AsyncClient(transport=httpx.MockTransport(self.answer))
        return VoyageEmbedder(http, SecretStr("test-key"), self.sleep)


async def test_vectors_match_their_texts_across_batches() -> None:
    voyage = FakeVoyage()
    texts = ["x" * (n % 7 + 1) for n in range(300)]

    vectors = await voyage.embedder().embed_documents(texts)

    assert [vector[0] for vector in vectors] == [len(text) for text in texts]
    assert [len(body["input"]) for body in voyage.bodies] == [128, 128, 44]
    assert {body["input_type"] for body in voyage.bodies} == {"document"}


async def test_questions_are_marked_as_queries() -> None:
    voyage = FakeVoyage()
    await voyage.embedder().embed_query("How?")
    assert voyage.bodies[0]["input_type"] == "query"


async def test_temporary_failures_are_tried_again_with_growing_waits() -> None:
    voyage = FakeVoyage(429, 503)
    assert len(await voyage.embedder().embed_documents(["x"])) == 1
    assert voyage.waits == [2, 4]


async def test_it_gives_up_eventually_without_quoting_the_answer() -> None:
    voyage = FakeVoyage(*[500] * MAX_TRIES)
    with pytest.raises(EmbeddingError) as error:
        await voyage.embedder().embed_documents(["x"])
    assert "private detail" not in str(error.value)


async def test_a_rejected_key_is_not_tried_again() -> None:
    voyage = FakeVoyage(401)
    with pytest.raises(EmbeddingConfigurationError):
        await voyage.embedder().embed_documents(["x"])
    assert voyage.waits == []


async def test_vectors_of_the_wrong_size_are_refused() -> None:
    voyage = FakeVoyage()
    voyage.dimensions = 3
    with pytest.raises(EmbeddingError, match="bad data"):
        await voyage.embedder().embed_documents(["x"])
