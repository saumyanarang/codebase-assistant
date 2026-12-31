"""Tests for the Voyage AI client. A fake clock makes every wait instant."""

import json

import httpx2 as httpx
import pytest
from pydantic import SecretStr

from app.services.embeddings import (
    EMBEDDING_DIMENSIONS,
    MAX_BATCH_TEXTS,
    MAX_TRIES,
    WINDOW_SECONDS,
    EmbeddingConfigurationError,
    EmbeddingError,
    EmbeddingLimitError,
    VoyageEmbedder,
)
from app.services.jobs import LEASE
from app.worker import EMBEDDING_TIMEOUT_SECONDS

pytestmark = pytest.mark.anyio


class FakeVoyage:
    """Answers with the queued statuses, then successfully within the free limits."""

    def __init__(self, *statuses: int) -> None:
        self.statuses = list(statuses)
        self.bodies: list[dict] = []
        self.waits: list[float] = []
        self.accepted: list[tuple[float, int]] = []
        self.refused = 0
        self.now = 1000.0
        self.dimensions = EMBEDDING_DIMENSIONS

    def answer(self, request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"] == "Bearer test-key"
        if self.statuses:
            status = self.statuses.pop(0)
            if status == 0:
                raise httpx.ConnectError("private detail")
            return httpx.Response(status, text="private detail")
        body = json.loads(request.content)
        # Dense code: fewer bytes per token than we measured with the real service.
        tokens = sum(len(text.encode()) for text in body["input"]) // 3
        recent = [used for time, used in self.accepted if time > self.now - 60]
        if len(recent) >= 3 or sum(recent) + tokens > 10_000:
            self.refused += 1
            return httpx.Response(429, text="private detail")
        self.accepted.append((self.now, tokens))
        self.bodies.append(body)
        data = [
            {"index": n, "embedding": [float(len(text))] * self.dimensions}
            for n, text in enumerate(body["input"])
        ]
        # The order is not promised, so give the worst one.
        return httpx.Response(200, json={"data": data[::-1]})

    async def sleep(self, seconds: float) -> None:
        self.waits.append(seconds)
        self.now += seconds

    def embedder(self) -> VoyageEmbedder:
        http = httpx.AsyncClient(transport=httpx.MockTransport(self.answer))
        return VoyageEmbedder(
            http, SecretStr("test-key"), self.sleep, clock=lambda: self.now
        )

    async def embed(self, texts: list[str]) -> list[list[float]]:
        batches = self.embedder().embed_documents(texts)
        return [vector async for batch in batches for vector in batch]


async def test_vectors_match_their_texts_across_batches() -> None:
    voyage = FakeVoyage()
    texts = ["x" * (n % 7 + 1) for n in range(300)]

    vectors = await voyage.embed(texts)

    assert [vector[0] for vector in vectors] == [len(text) for text in texts]
    sizes = [len(body["input"]) for body in voyage.bodies]
    assert sizes == [MAX_BATCH_TEXTS, MAX_BATCH_TEXTS, 44]
    assert {body["input_type"] for body in voyage.bodies} == {"document"}


async def test_a_whole_repository_stays_within_the_free_limits() -> None:
    voyage = FakeVoyage()
    # About the size of this project: 500 chunks and 250,000 characters.
    texts = ["x" * (100 + n % 9 * 100) for n in range(500)]

    assert len(await voyage.embed(texts)) == 500

    assert voyage.refused == 0
    assert max(tokens for _, tokens in voyage.accepted) <= 8_000
    # Slow, but not slower than it has to be.
    assert voyage.now - 1000 < 15 * 60


async def test_small_batches_leave_one_request_a_minute_for_questions() -> None:
    voyage = FakeVoyage()
    embedder = voyage.embedder()
    for _ in range(3):
        assert [batch async for batch in embedder.embed_documents(["x"])]
    # Two at once, and the third a minute later.
    assert voyage.waits == [WINDOW_SECONDS]


async def test_the_largest_possible_chunks_are_sent_one_at_a_time() -> None:
    voyage = FakeVoyage()
    await voyage.embed(["\u00e9" * 6_000] * 3)
    # Accents take two bytes, so each of these counts as about 4,000 tokens.
    assert [len(body["input"]) for body in voyage.bodies] == [1, 1, 1]
    assert voyage.refused == 0


async def test_questions_are_marked_as_queries() -> None:
    voyage = FakeVoyage()
    await voyage.embedder().embed_query("How?")
    assert voyage.bodies[0]["input_type"] == "query"


async def test_the_rate_limit_is_followed_by_a_full_minute_of_rest() -> None:
    voyage = FakeVoyage(429, 429)
    assert len(await voyage.embed(["x"])) == 1
    assert voyage.waits == [WINDOW_SECONDS, WINDOW_SECONDS]


async def test_other_temporary_failures_are_tried_again_sooner() -> None:
    voyage = FakeVoyage(503, 0)
    assert len(await voyage.embed(["x"])) == 1
    assert voyage.waits[:2] == [2, 4]


@pytest.mark.parametrize(
    ("status", "expected"), [(429, EmbeddingLimitError), (500, EmbeddingError)]
)
async def test_it_gives_up_eventually(
    status: int, expected: type[EmbeddingError]
) -> None:
    voyage = FakeVoyage(*[status] * MAX_TRIES)
    with pytest.raises(expected):
        await voyage.embed(["x"])
    assert voyage.statuses == []
    assert voyage.bodies == []


async def test_a_job_keeps_its_lease_even_if_every_try_is_slow() -> None:
    voyage = FakeVoyage(429, 429, 429)
    await voyage.embed(["x"])
    waiting = sum(voyage.waits) + WINDOW_SECONDS
    assert waiting + MAX_TRIES * EMBEDDING_TIMEOUT_SECONDS < LEASE.total_seconds()


async def test_a_question_does_not_wait_for_the_rate_limit() -> None:
    voyage = FakeVoyage(429)
    with pytest.raises(EmbeddingLimitError):
        await voyage.embedder().embed_query("How?")
    assert voyage.waits == []


async def test_a_rejected_key_is_not_tried_again() -> None:
    voyage = FakeVoyage(401)
    with pytest.raises(EmbeddingConfigurationError):
        await voyage.embed(["x"])
    assert voyage.waits == []


@pytest.mark.parametrize(
    ("status", "logged"), [(429, "status 429"), (401, "status 401"), (0, "Connect")]
)
async def test_the_log_names_the_problem_but_nothing_private(
    status: int, logged: str, caplog: pytest.LogCaptureFixture
) -> None:
    voyage = FakeVoyage(*[status] * MAX_TRIES)
    with pytest.raises(EmbeddingError) as error:
        await voyage.embed(["secret_code()"])

    assert logged in caplog.text
    for private in ("private detail", "test-key", "secret_code"):
        assert private not in caplog.text + str(error.value)


async def test_vectors_of_the_wrong_size_are_refused() -> None:
    voyage = FakeVoyage()
    voyage.dimensions = 3
    with pytest.raises(EmbeddingError, match="bad data"):
        await voyage.embed(["x"])
