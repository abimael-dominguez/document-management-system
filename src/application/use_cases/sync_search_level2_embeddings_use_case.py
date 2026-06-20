"""Use case for Search Level 2 embedding synchronization."""

from __future__ import annotations

from datetime import datetime, timezone

from src.application.dtos.search_level2_embedding_sync_dto import (
    SearchLevel2EmbeddingSyncRequestDto,
    SearchLevel2EmbeddingSyncResultDto,
)
from src.application.interfaces.embedding_provider import EmbeddingProvider
from src.application.interfaces.search_level2_embedding_sync_repository import (
    SearchLevel2EmbeddingSyncRepository,
    SearchLevel2EmbeddingUpdate,
)


class SyncSearchLevel2EmbeddingsUseCase:
    """Generate and persist document vectors for Search Level 2 semantic retrieval."""

    def __init__(
        self,
        *,
        embedding_provider: EmbeddingProvider,
        embedding_repository: SearchLevel2EmbeddingSyncRepository,
    ) -> None:
        self._embedding_provider = embedding_provider
        self._embedding_repository = embedding_repository

    def run(self, *, request: SearchLevel2EmbeddingSyncRequestDto) -> SearchLevel2EmbeddingSyncResultDto:
        """Sync eligible embedding sources without exposing source text to callers."""

        normalized_content_types = [content_type.strip().lower() for content_type in request.content_types if content_type.strip()]
        sources = self._embedding_repository.list_embedding_sources(
            content_types=normalized_content_types,
            model=request.model,
            dimensions=request.dimensions,
            limit=request.limit,
            force=request.force,
        )
        embedding_ids = [source.embedding_id for source in sources]
        if request.dry_run or not sources:
            return SearchLevel2EmbeddingSyncResultDto(
                scanned_count=len(sources),
                updated_count=0,
                dry_run=request.dry_run,
                model=request.model,
                dimensions=request.dimensions,
                content_types=normalized_content_types,
                embedding_ids=embedding_ids,
            )

        generated_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
        updates = [
            SearchLevel2EmbeddingUpdate(
                embedding_id=source.embedding_id,
                vector=self._embedding_provider.embed_text(
                    text=source.source_text,
                    model=request.model,
                    dimensions=request.dimensions,
                ),
                vector_dims=request.dimensions,
                embedding_model=request.model,
                embedding_version=request.embedding_version,
                vector_generated_at=generated_at,
            )
            for source in sources
        ]
        self._embedding_repository.ensure_embedding_vector_index(dimensions=request.dimensions)
        updated_count = self._embedding_repository.upsert_embedding_vectors(updates=updates)
        return SearchLevel2EmbeddingSyncResultDto(
            scanned_count=len(sources),
            updated_count=updated_count,
            dry_run=False,
            model=request.model,
            dimensions=request.dimensions,
            content_types=normalized_content_types,
            embedding_ids=embedding_ids,
        )
