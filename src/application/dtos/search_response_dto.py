"""Response DTO for deterministic Search Level 1 search."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from src.application.dtos.document_result_dto import DocumentResultDto
from src.application.dtos.graph_recommendation_dto import GraphRecommendationResponseDto
from src.application.dtos.search_debug_dto import SearchDebugDto
from src.application.dtos.search_intent_dto import SearchIntentDto


class SearchAggregateRowDto(BaseModel):
    """One visible aggregate bucket for Search Level 1 analytics."""

    key: str | None = None
    label: str
    value: int
    blocked_by_policy_count: int = 0


class SearchAggregateDto(BaseModel):
    """Count or breakdown answer produced by the controlled planner."""

    title: str
    summary: str
    operation: str = "count"
    group_by: str | None = None
    total_visible: int = 0
    rows: list[SearchAggregateRowDto] = Field(default_factory=list)


class SearchGuidanceDto(BaseModel):
    """Helpful response for valid but not-yet-implemented capabilities."""

    title: str
    message: str
    suggested_prompts: list[str] = Field(default_factory=list)


class SearchResponseDto(BaseModel):
    """Authorized results plus interpreted intent, filters, and audit metadata."""

    thread_id: str
    interpreted_intent: SearchIntentDto
    answer_type: str = "documents"
    results: list[DocumentResultDto] = Field(default_factory=list)
    aggregate: SearchAggregateDto | None = None
    recommendations: GraphRecommendationResponseDto | None = None
    guidance: SearchGuidanceDto | None = None
    applied_filters: dict[str, Any] = Field(default_factory=dict)
    fallback_strategy: str = "none"
    blocked_by_policy_count: int = 0
    model_used: str | None = None
    debug: SearchDebugDto | None = None
    audit_id: str
