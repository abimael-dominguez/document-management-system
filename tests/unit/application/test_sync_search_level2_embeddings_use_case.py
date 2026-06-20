"""Tests for Search Level 2 embedding synchronization orchestration."""

from __future__ import annotations

import unittest

from src.application.dtos.search_level2_embedding_sync_dto import SearchLevel2EmbeddingSyncRequestDto
from src.application.interfaces.embedding_provider import EmbeddingProvider
from src.application.interfaces.search_level2_embedding_sync_repository import (
    SearchLevel2EmbeddingSource,
    SearchLevel2EmbeddingSyncRepository,
    SearchLevel2EmbeddingUpdate,
)
from src.application.use_cases.sync_search_level2_embeddings_use_case import (
    SyncSearchLevel2EmbeddingsUseCase,
)


class FakeEmbeddingProvider(EmbeddingProvider):
    """Deterministic embedding provider for Search Level 2 sync tests."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str, int]] = []

    def embed_text(self, *, text: str, model: str, dimensions: int) -> list[float]:
        self.calls.append((text, model, dimensions))
        return [0.25] * dimensions


class FakeEmbeddingRepository(SearchLevel2EmbeddingSyncRepository):
    """In-memory repository that records Search Level 2 sync calls."""

    def __init__(self) -> None:
        self.sources = [
            SearchLevel2EmbeddingSource(
                embedding_id="emb_DOC001_abstract",
                doc_id="DOC001",
                content_type="abstract",
                source_text="Documento de prueba para embeddings.",
                source_text_hash="hash_1",
                content_fingerprint="fp_1",
                dirty_reason="initial_load",
            )
        ]
        self.ensure_index_calls: list[int] = []
        self.updates: list[SearchLevel2EmbeddingUpdate] = []
        self.force = False

    def list_embedding_sources(
        self,
        *,
        content_types: list[str],
        model: str,
        dimensions: int,
        limit: int,
        force: bool = False,
    ) -> list[SearchLevel2EmbeddingSource]:
        self.force = force
        return self.sources[:limit]

    def upsert_embedding_vectors(self, *, updates: list[SearchLevel2EmbeddingUpdate]) -> int:
        self.updates.extend(updates)
        return len(updates)

    def ensure_embedding_vector_index(self, *, dimensions: int, similarity_function: str = "cosine") -> None:
        self.ensure_index_calls.append(dimensions)


class SyncSearchLevel2EmbeddingsUseCaseTest(unittest.TestCase):
    def test_dry_run_lists_sources_without_generating_vectors(self):
        provider = FakeEmbeddingProvider()
        repository = FakeEmbeddingRepository()
        use_case = SyncSearchLevel2EmbeddingsUseCase(
            embedding_provider=provider,
            embedding_repository=repository,
        )

        result = use_case.run(
            request=SearchLevel2EmbeddingSyncRequestDto(
                dry_run=True,
                limit=10,
                model="text-embedding-3-large",
                dimensions=1024,
            )
        )

        self.assertEqual(result.scanned_count, 1)
        self.assertEqual(result.updated_count, 0)
        self.assertEqual(result.embedding_ids, ["emb_DOC001_abstract"])
        self.assertEqual(provider.calls, [])
        self.assertEqual(repository.updates, [])
        self.assertEqual(repository.ensure_index_calls, [])

    def test_sync_generates_vectors_and_upserts_updates(self):
        provider = FakeEmbeddingProvider()
        repository = FakeEmbeddingRepository()
        use_case = SyncSearchLevel2EmbeddingsUseCase(
            embedding_provider=provider,
            embedding_repository=repository,
        )

        result = use_case.run(
            request=SearchLevel2EmbeddingSyncRequestDto(
                force=True,
                limit=10,
                model="text-embedding-3-large",
                dimensions=8,
                embedding_version="v-test",
            )
        )

        self.assertTrue(repository.force)
        self.assertEqual(result.updated_count, 1)
        self.assertEqual(repository.ensure_index_calls, [8])
        self.assertEqual(len(repository.updates), 1)
        self.assertEqual(repository.updates[0].embedding_id, "emb_DOC001_abstract")
        self.assertEqual(repository.updates[0].vector_dims, 8)
        self.assertEqual(repository.updates[0].embedding_version, "v-test")
        self.assertEqual(provider.calls[0][1:], ("text-embedding-3-large", 8))


if __name__ == "__main__":
    unittest.main()
