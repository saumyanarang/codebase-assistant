"""Embeds text without a network or an AI model."""

import hashlib
import math
import re
from collections.abc import AsyncIterator, Sequence

from app.services.embeddings import EMBEDDING_DIMENSIONS


class FakeEmbedder:
    """Gives texts that share words similar vectors.

    Each word adds to one position of the vector. Real embeddings also recognise
    different words with the same meaning, which this cannot.
    """

    def __init__(self) -> None:
        self.documents: list[str] = []
        self.error: Exception | None = None

    async def embed_documents(
        self, texts: Sequence[str]
    ) -> AsyncIterator[list[list[float]]]:
        if self.error is not None:
            raise self.error
        self.documents += texts
        for text in texts:
            yield [self._embed(text)]

    async def embed_query(self, text: str) -> list[float]:
        if self.error is not None:
            raise self.error
        return self._embed(text)

    def _embed(self, text: str) -> list[float]:
        vector = [0.0] * EMBEDDING_DIMENSIONS
        for word in re.findall(r"[a-z]+", text.lower()):
            digest = hashlib.sha256(word.encode()).digest()
            vector[int.from_bytes(digest[:4]) % EMBEDDING_DIMENSIONS] += 1
        length = math.sqrt(sum(value * value for value in vector)) or 1
        return [value / length for value in vector]
