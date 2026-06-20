"""DTOs for Search Level 3 consultative synthesis.

Search Level 3 consumes a safe Search Level 2 evidence packet and produces a
long-form memo with clickable citations. The DTOs intentionally keep the public
contract separate from SL2 retrieval so generation can evolve without weakening
ABAC, redaction, or graph-query controls.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

from src.application.dtos.auth_context_dto import AuthContextDto
from src.application.dtos.document_result_dto import DocumentResultDto
from src.application.dtos.search_capability_plan_dto import SearchCapabilityFiltersDto
from src.application.dtos.search_debug_dto import SearchDebugDto
from src.application.dtos.search_intent_dto import SearchIntentDto
from src.application.dtos.search_level2_evidence_dto import (
    SearchLevel2EvidenceCitationDto,
    SearchLevel2EvidenceDocumentDto,
)


SearchLevel3Mode = Literal[
    "po_discovery",
    "sales_executive",
    "finance_executive",
    "cybersecurity",
    "architecture_technology",
    "brief_discovery",
    "document_recommender",
]


def normalize_search_level3_mode(value: Any) -> Any:
    """Map deprecated public mode aliases to the current contract."""

    if value == "graphrag_recommendation":
        return "brief_discovery"
    if value == "book_recommender":
        return "document_recommender"
    return value


class SearchLevel3RequestDto(BaseModel):
    """Input for a consultative memo grounded in authorized SL2 evidence."""

    prompt: str = Field(min_length=1, max_length=6000)
    user: AuthContextDto
    thread_id: str | None = None
    limit: int = Field(default=10, ge=1, le=50)
    model: str | None = Field(default=None, min_length=1, max_length=100)
    debug: bool = False
    context_doc_ids: list[str] = Field(default_factory=list, max_length=50)
    filters: SearchCapabilityFiltersDto | None = None
    filter_mode: Literal["merge", "replace"] = "merge"
    synthesis_mode: SearchLevel3Mode = "po_discovery"
    include_reviews: bool = True

    @field_validator("synthesis_mode", mode="before")
    @classmethod
    def _normalize_synthesis_mode(cls, value: Any) -> Any:
        return normalize_search_level3_mode(value)


class SearchLevel3TemplateDto(BaseModel):
    """Versioned synthesis template selected by the user-facing mode."""

    mode: SearchLevel3Mode
    version: str
    display_name: str
    system_prompt: str
    section_instructions: list[str] = Field(default_factory=list)


class SearchLevel3RetrievalPlanDto(BaseModel):
    """Internal SL3 retrieval prompt plan used before safe evidence synthesis."""

    original_prompt: str
    retrieval_prompt: str
    mode: SearchLevel3Mode
    planner_version: str
    mode_terms: list[str] = Field(default_factory=list)


class SearchLevel3ReviewInsightDto(BaseModel):
    """Safe user-review signal available to the synthesis model."""

    doc_id: str
    title: str
    summary_text: str | None = None
    avg_rating: float = 0.0
    review_count: int = 0
    topics: list[str] = Field(default_factory=list)
    status: str = "unavailable"


class SearchLevel3SynthesisPromptDto(BaseModel):
    """Final prompt payload sent to the synthesis provider."""

    system_prompt: str
    user_prompt: str
    template_version: str
    mode: SearchLevel3Mode
    model: str | None = None


class SearchLevel3CitationValidationDto(BaseModel):
    """Citation validation result without exposing source text."""

    generated_citation_ids: list[str] = Field(default_factory=list)
    missing_citation_ids: list[str] = Field(default_factory=list)


class SearchLevel3ResponseDto(BaseModel):
    """Consultative memo plus compatibility fields for the existing UI shell."""

    thread_id: str
    answer_type: str = "synthesis"
    answer_markdown: str
    citations: list[SearchLevel2EvidenceCitationDto] = Field(default_factory=list)
    review_insights: list[SearchLevel3ReviewInsightDto] = Field(default_factory=list)
    evidence_documents: list[SearchLevel2EvidenceDocumentDto] = Field(default_factory=list)
    blocked_evidence_count: int = 0
    synthesis_mode: SearchLevel3Mode
    template_version: str
    model_used: str | None = None
    audit_id: str
    debug: dict[str, Any] | SearchDebugDto | None = None
    results: list[DocumentResultDto] = Field(default_factory=list)
    interpreted_intent: SearchIntentDto | None = None
    applied_filters: dict[str, Any] = Field(default_factory=dict)
    fallback_strategy: str = "none"
    blocked_by_policy_count: int = 0
