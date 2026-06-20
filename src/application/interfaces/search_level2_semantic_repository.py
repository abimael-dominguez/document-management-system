"""Application port for Search Level 2 semantic retrieval."""

from __future__ import annotations

from abc import ABC, abstractmethod

from src.application.dtos.search_debug_dto import SearchDebugQueryDto
from src.domain.entities.document_candidate import DocumentCandidate
from src.domain.entities.search_filters import SearchFilters
from src.domain.entities.user_context import UserContext


class SearchLevel2SemanticRepository(ABC):
    """Retrieve semantically similar documents from a replaceable vector backend."""

    @abstractmethod
    def search_semantic_candidates(
        self,
        *,
        query_vector: list[float],
        filters: SearchFilters,
        user: UserContext,
        limit: int,
    ) -> list[DocumentCandidate]:
        """Return candidates using vector similarity plus controlled metadata filters."""

    @abstractmethod
    def describe_semantic_search_query(
        self,
        *,
        filters: SearchFilters,
        user: UserContext,
        limit: int,
        dimensions: int,
    ) -> SearchDebugQueryDto:
        """Return provider-neutral diagnostics for the semantic retrieval step."""
