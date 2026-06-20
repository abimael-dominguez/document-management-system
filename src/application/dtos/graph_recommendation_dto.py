"""DTOs for graph-based document recommendations."""

from __future__ import annotations

from pydantic import BaseModel, Field

from src.application.dtos.document_result_dto import DocumentResultDto
from src.application.dtos.search_debug_dto import SearchDebugQueryDto


class GraphRecommendationRequestDto(BaseModel):
    """Request for deterministic graph-neighborhood recommendations."""

    seed_doc_ids: list[str] = Field(default_factory=list, max_length=50)
    excluded_doc_ids: list[str] = Field(default_factory=list, max_length=50)
    limit: int = Field(default=10, ge=1, le=20)
    debug: bool = False


class GraphRecommendationDebugDto(BaseModel):
    """Optional graph recommender diagnostics for local/demo use."""

    executed_query: SearchDebugQueryDto | None = None


class GraphRecommendationDto(BaseModel):
    """One authorized graph recommendation and its explanation."""

    document: DocumentResultDto
    shared_topic_count: int = 0
    jaccard_score: float = 0.0
    cosine_score: float = 0.0
    recommender_score: float = 0.0
    recommendation_type: str = "Relacionado directo"
    shared_topics: list[dict[str, str | None]] = Field(default_factory=list)
    differentiator_topics: list[dict[str, str | None]] = Field(default_factory=list)


class GraphRecommendationResponseDto(BaseModel):
    """Graph recommendation response shown in the inspector."""

    recommendations: list[GraphRecommendationDto] = Field(default_factory=list)
    blocked_by_policy_count: int = 0
    debug: GraphRecommendationDebugDto | None = None
