"""Unavailable embedding provider used when Search Level 2 credentials are absent."""

from __future__ import annotations

from src.application.interfaces.embedding_provider import EmbeddingProvider


class SearchLevel2UnavailableEmbeddingProvider(EmbeddingProvider):
    """Fail fast so Search Level 2 can fall back to Level 1 without startup failure."""

    def embed_text(self, *, text: str, model: str, dimensions: int | None = None) -> list[float]:
        """Raise a clear runtime error when embeddings are not configured."""

        _ = (text, model, dimensions)
        raise RuntimeError("Search Level 2 embeddings are not configured.")
