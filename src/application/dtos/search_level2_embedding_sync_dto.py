"""DTOs for Search Level 2 embedding synchronization."""

from __future__ import annotations

from pydantic import BaseModel, Field


class SearchLevel2EmbeddingSyncRequestDto(BaseModel):
    """Typed request for syncing document embeddings into the vector backend."""

    model: str = Field(default="text-embedding-3-large", min_length=1)
    dimensions: int = Field(default=1024, ge=1)
    content_types: list[str] = Field(default_factory=lambda: ["abstract", "reviews_summary"])
    limit: int = Field(default=500, ge=1, le=5000)
    force: bool = False
    dry_run: bool = False
    embedding_version: str = Field(default="v1", min_length=1)


class SearchLevel2EmbeddingSyncResultDto(BaseModel):
    """Summary returned after a Search Level 2 embedding sync run."""

    scanned_count: int
    updated_count: int
    dry_run: bool
    model: str
    dimensions: int
    content_types: list[str]
    embedding_ids: list[str] = Field(default_factory=list)
