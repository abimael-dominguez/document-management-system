"""Application port for Search Level 2 embedding generation."""

from __future__ import annotations

from abc import ABC, abstractmethod


class EmbeddingProvider(ABC):
    """Generate query or document embeddings without leaking provider details."""

    @abstractmethod
    def embed_text(self, *, text: str, model: str, dimensions: int | None = None) -> list[float]:
        """Return one embedding vector for the provided text."""
