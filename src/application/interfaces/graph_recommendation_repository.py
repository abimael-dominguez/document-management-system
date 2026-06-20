"""Application port for graph recommendation retrieval."""

from __future__ import annotations

from abc import ABC, abstractmethod

from src.application.dtos.search_debug_dto import SearchDebugQueryDto
from src.domain.entities.graph_recommendation_candidate import GraphRecommendationCandidate
from src.domain.entities.user_context import UserContext


class GraphRecommendationRepository(ABC):
    """Read graph-neighborhood recommendation candidates."""

    @abstractmethod
    def list_graph_recommendation_candidates(
        self,
        *,
        seed_doc_ids: list[str],
        excluded_doc_ids: list[str],
        user: UserContext,
        limit: int,
    ) -> list[GraphRecommendationCandidate]:
        """Return recommendation candidates using graph similarity analytics."""

    @abstractmethod
    def describe_graph_recommendation_query(
        self,
        *,
        seed_doc_ids: list[str],
        excluded_doc_ids: list[str],
        user: UserContext,
        limit: int,
    ) -> SearchDebugQueryDto:
        """Return the provider query template and parameters used for recommendations."""
