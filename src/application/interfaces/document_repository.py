"""Application port for controlled document graph retrieval."""

from __future__ import annotations

from abc import ABC, abstractmethod

from src.application.dtos.search_debug_dto import SearchDebugQueryDto
from src.domain.entities.document_candidate import DocumentCandidate
from src.domain.entities.search_filters import SearchFilters
from src.domain.entities.user_context import UserContext


class DocumentRepository(ABC):
    """Read documents and authorization facts from the graph."""

    @abstractmethod
    def search_candidates(
        self,
        *,
        filters: SearchFilters,
        user: UserContext,
        limit: int,
    ) -> list[DocumentCandidate]:
        """Return candidate documents using controlled, parameterized queries."""

    @abstractmethod
    def describe_search_query(
        self,
        *,
        filters: SearchFilters,
        user: UserContext,
        limit: int,
    ) -> SearchDebugQueryDto:
        """Return the controlled query and parameters used for candidate search."""

    @abstractmethod
    def get_document(
        self,
        *,
        doc_id: str,
        user: UserContext,
    ) -> DocumentCandidate | None:
        """Return one document with access facts, if it exists."""

    @abstractmethod
    def get_user_context(self, *, person_id: str) -> UserContext | None:
        """Return trusted user organization values for authorization."""
