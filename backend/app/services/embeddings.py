"""Turns text into vectors with Voyage AI.

An embedding is a list of numbers that represents meaning: texts about similar
things get similar vectors, which is what makes search by meaning possible.
"""

import asyncio
import logging
import time
from collections import deque
from collections.abc import AsyncIterator, Awaitable, Callable, Iterator, Sequence
from typing import Literal, Protocol

import httpx2 as httpx
from pydantic import BaseModel, SecretStr, ValidationError

EMBEDDING_URL = "https://ai.mongodb.com/v1/embeddings"
EMBEDDING_MODEL = "voyage-code-4"
# Must equal the size of the chunks.embedding column.
EMBEDDING_DIMENSIONS = 1024

# Without a payment method, Voyage allows 3 requests and 10,000 tokens per minute.
# Stay below both. The request left over lets someone ask a question meanwhile.
WINDOW_SECONDS = 61
REQUESTS_PER_WINDOW = 2
TOKENS_PER_WINDOW = 9_000
MAX_BATCH_TOKENS = 8_000
MAX_BATCH_TEXTS = 128
# Counting exactly would need the model's tokenizer. Code has about 4 bytes per
# token, so assuming 3 leaves room for error.
BYTES_PER_TOKEN = 3
# All tries of one batch, with their waits, must take less time than a job's lease.
MAX_TRIES = 4

logger = logging.getLogger(__name__)


class EmbeddingError(Exception):
    """The embedding service failed. Trying again later may help."""


class EmbeddingLimitError(EmbeddingError):
    """The rate limit is reached."""

    retry_after = WINDOW_SECONDS

    def __init__(self) -> None:
        super().__init__("The embedding service's rate limit is reached")


class EmbeddingConfigurationError(EmbeddingError):
    """The service rejected our key or request. Trying again will not help."""


class Embedder(Protocol):
    """Anything that can embed text. Tests use one that needs no network."""

    def embed_documents(self, texts: Sequence[str]) -> AsyncIterator[list[list[float]]]:
        """Embed the texts in order, returning the vectors of one batch at a time."""
        ...

    async def embed_query(self, text: str) -> list[float]: ...


class _Item(BaseModel):
    index: int
    embedding: list[float]


class _Response(BaseModel):
    data: list[_Item]


class VoyageEmbedder:
    """Embeds text with the Voyage AI API."""

    def __init__(
        self,
        http: httpx.AsyncClient,
        api_key: SecretStr,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        max_tries: int = MAX_TRIES,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._pace = _Pace(clock, sleep)
        self._max_tries = max_tries
        self._http = http
        self._api_key = api_key
        self._sleep = sleep

    async def embed_documents(
        self, texts: Sequence[str]
    ) -> AsyncIterator[list[list[float]]]:
        """Embed code to be searched, slowly enough for the free rate limit.

        Yields after every batch, because there can be a minute between two.
        """
        for batch in _batches(texts):
            yield await self._embed(batch, "document")

    async def embed_query(self, text: str) -> list[float]:
        """Embed a question. The model treats questions and documents differently."""
        return (await self._embed([text], "query"))[0]

    async def _embed(
        self, texts: list[str], input_type: Literal["document", "query"]
    ) -> list[list[float]]:
        body = {
            "model": EMBEDDING_MODEL,
            "input": texts,
            "input_type": input_type,
            "output_dimension": EMBEDDING_DIMENSIONS,
        }
        tokens = sum(map(_estimate_tokens, texts))
        response = await self._post(body, tokens, patient=input_type == "document")
        try:
            items = _Response.model_validate_json(response.content).data
        except ValidationError:
            raise EmbeddingError("The embedding service sent bad data") from None
        items.sort(key=lambda item: item.index)
        if [item.index for item in items] != list(range(len(texts))) or any(
            len(item.embedding) != EMBEDDING_DIMENSIONS for item in items
        ):
            raise EmbeddingError("The embedding service sent bad data")
        return [item.embedding for item in items]

    async def _post(
        self, body: dict[str, object], tokens: int, *, patient: bool
    ) -> httpx.Response:
        """Send a request, and try again after temporary failures.

        Indexing is patient: it waits for the rate limit. A person asking a question
        should not wait a minute, so then reaching the limit is an error at once.
        """
        headers = {"Authorization": f"Bearer {self._api_key.get_secret_value()}"}
        limited = False
        problem = ""
        for attempt in range(1, self._max_tries + 1):
            if patient:
                await self._pace.wait_for(tokens)
            status = None
            try:
                response = await self._http.post(
                    EMBEDDING_URL, json=body, headers=headers
                )
                if response.is_success:
                    return response
                status = response.status_code
                problem = f"status {status}"
            except httpx.HTTPError as error:
                problem = type(error).__name__
            finally:
                # Failed requests may count towards the limit too.
                if patient:
                    self._pace.add(tokens)
            # Never log the answer itself: it could quote our code.
            logger.warning(
                "Voyage request failed: %s (try %s of %s, about %s tokens)",
                problem,
                attempt,
                self._max_tries,
                tokens,
            )
            limited = status == 429
            if limited and not patient:
                break
            if status is not None and not limited and status < 500:
                raise EmbeddingConfigurationError(
                    f"The embedding service rejected the request ({problem})"
                )
            if attempt < self._max_tries:
                await self._sleep(WINDOW_SECONDS if limited else 2**attempt)
        if limited:
            raise EmbeddingLimitError
        raise EmbeddingError(f"The embedding service is unavailable ({problem})")


class _Pace:
    """Keeps requests within the limits by remembering those of the last minute."""

    def __init__(
        self, clock: Callable[[], float], sleep: Callable[[float], Awaitable[None]]
    ) -> None:
        self._clock = clock
        self._sleep = sleep
        self._sent: deque[tuple[float, int]] = deque()

    def add(self, tokens: int) -> None:
        self._sent.append((self._clock(), tokens))

    async def wait_for(self, tokens: int) -> None:
        """Wait until a request with this many tokens is allowed."""
        while True:
            now = self._clock()
            while self._sent and self._sent[0][0] + WINDOW_SECONDS <= now:
                self._sent.popleft()
            used = sum(sent for _, sent in self._sent)
            if not self._sent or (
                len(self._sent) < REQUESTS_PER_WINDOW
                and used + tokens <= TOKENS_PER_WINDOW
            ):
                return
            # Until the oldest request no longer counts.
            await self._sleep(max(0.1, self._sent[0][0] + WINDOW_SECONDS - now))


def _estimate_tokens(text: str) -> int:
    return len(text.encode()) // BYTES_PER_TOKEN + 1


def _batches(texts: Sequence[str]) -> Iterator[list[str]]:
    """Group texts so that no request exceeds the service's limits."""
    batch: list[str] = []
    tokens = 0
    for text in texts:
        added = _estimate_tokens(text)
        too_long = tokens + added > MAX_BATCH_TOKENS
        if batch and (too_long or len(batch) == MAX_BATCH_TEXTS):
            yield batch
            batch, tokens = [], 0
        batch.append(text)
        tokens += added
    if batch:
        yield batch
