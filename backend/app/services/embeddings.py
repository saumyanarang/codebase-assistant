"""Turns text into vectors with Voyage AI.

An embedding is a list of numbers that represents meaning: texts about similar
things get similar vectors, which is what makes search by meaning possible.
"""

import asyncio
from collections.abc import Awaitable, Callable, Iterator, Sequence
from typing import Literal, Protocol

import httpx2 as httpx
from pydantic import BaseModel, SecretStr, ValidationError

EMBEDDING_URL = "https://ai.mongodb.com/v1/embeddings"
EMBEDDING_MODEL = "voyage-code-4"
# Must equal the size of the chunks.embedding column.
EMBEDDING_DIMENSIONS = 1024

MAX_BATCH_TEXTS = 128
MAX_BATCH_CHARACTERS = 150_000
MAX_TRIES = 6


class EmbeddingError(Exception):
    """The embedding service failed. Trying again later may help."""


class EmbeddingConfigurationError(EmbeddingError):
    """The service rejected our key or request. Trying again will not help."""


class Embedder(Protocol):
    """Anything that can embed text. Tests use one that needs no network."""

    async def embed_documents(self, texts: Sequence[str]) -> list[list[float]]: ...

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
    ) -> None:
        self._max_tries = max_tries
        self._http = http
        self._api_key = api_key
        self._sleep = sleep

    async def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        """Embed code to be searched. Returns one vector per text, in order."""
        vectors: list[list[float]] = []
        for batch in _batches(texts):
            vectors += await self._embed(batch, "document")
        return vectors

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
        response = await self._post(body)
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

    async def _post(self, body: dict[str, object]) -> httpx.Response:
        """Send a request, waiting and trying again after temporary failures."""
        headers = {"Authorization": f"Bearer {self._api_key.get_secret_value()}"}
        problem = ""
        for attempt in range(self._max_tries):
            if attempt:
                await self._sleep(2**attempt)
            try:
                response = await self._http.post(
                    EMBEDDING_URL, json=body, headers=headers
                )
            except httpx.HTTPError as error:
                problem = type(error).__name__
                continue
            if response.is_success:
                return response
            problem = f"status {response.status_code}"
            if response.status_code != 429 and response.status_code < 500:
                raise EmbeddingConfigurationError(
                    f"The embedding service rejected the request ({problem})"
                )
        raise EmbeddingError(f"The embedding service is unavailable ({problem})")


def _batches(texts: Sequence[str]) -> Iterator[list[str]]:
    """Group texts so that no request exceeds the service's limits."""
    batch: list[str] = []
    characters = 0
    for text in texts:
        too_long = characters + len(text) > MAX_BATCH_CHARACTERS
        if batch and (too_long or len(batch) == MAX_BATCH_TEXTS):
            yield batch
            batch, characters = [], 0
        batch.append(text)
        characters += len(text)
    if batch:
        yield batch
