"""Application port for the Search Level 2 hybrid search workflow."""

from __future__ import annotations

from abc import ABC, abstractmethod

from src.application.dtos.search_request_dto import SearchRequestDto
from src.application.dtos.search_response_dto import SearchResponseDto


class SearchLevel2Workflow(ABC):
    """Run hybrid GraphRAG retrieval with embeddings and backend-owned ABAC."""

    @abstractmethod
    def run(self, *, request: SearchRequestDto) -> SearchResponseDto:
        """Execute one Search Level 2 request and return an audit trail."""
