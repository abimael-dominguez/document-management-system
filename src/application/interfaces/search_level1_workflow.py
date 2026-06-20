"""Application port for the deterministic Search Level 1 search workflow."""

from __future__ import annotations

from abc import ABC, abstractmethod

from src.application.dtos.search_request_dto import SearchRequestDto
from src.application.dtos.search_response_dto import SearchResponseDto


class SearchLevel1Workflow(ABC):
    """Run GraphRAG retrieval with controlled queries and backend-owned ABAC."""

    @abstractmethod
    def run(self, *, request: SearchRequestDto) -> SearchResponseDto:
        """Execute one deterministic search request and return an audit trail."""
