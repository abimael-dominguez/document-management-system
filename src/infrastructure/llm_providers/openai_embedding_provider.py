"""OpenAI adapter for Search Level 2 embedding generation."""

from __future__ import annotations

from src.application.interfaces.embedding_provider import EmbeddingProvider


class OpenAIEmbeddingProvider(EmbeddingProvider):
    """Generate embeddings with OpenAI while keeping provider details out of use cases."""

    def __init__(self, *, api_key: str, base_url: str | None = None) -> None:
        try:
            from openai import OpenAI
        except ImportError as exc:
            raise RuntimeError("Install openai to use OpenAIEmbeddingProvider.") from exc

        self._client = OpenAI(api_key=api_key, base_url=base_url)

    def embed_text(self, *, text: str, model: str, dimensions: int | None = None) -> list[float]:
        """Return one float embedding vector for Search Level 2."""

        kwargs = {
            "model": model,
            "input": text,
            "encoding_format": "float",
        }
        if dimensions:
            kwargs["dimensions"] = dimensions
        response = self._client.embeddings.create(**kwargs)
        if not response.data:
            raise RuntimeError("OpenAI embeddings response did not include data.")
        return list(response.data[0].embedding)
