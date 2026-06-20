"""Request DTO for deterministic Search Level 1 document search."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from src.application.dtos.auth_context_dto import AuthContextDto
from src.application.dtos.search_capability_plan_dto import SearchCapabilityFiltersDto


class SearchRequestDto(BaseModel):
    """Typed user prompt, explicit chips, and controlled retrieval options.

    ``retrieval_purpose`` is intentionally an application-internal execution
    hint. HTTP routes build this DTO with the default ``interactive`` value, so
    external callers cannot force evidence mode. Search Level 3 is the trusted
    caller that sets ``synthesis_evidence`` when it needs citable documents
    instead of an interactive analytics/recommendation response.

    ``semantic_query`` is also internal. It lets trusted orchestration improve
    vector retrieval while preserving the original prompt for intent parsing,
    ABAC, redaction, audit, and text-relevance checks.

    ``relax_inferred_filters`` is a second-pass internal recovery hint. SL3 uses
    it only after a normal evidence search returns no visible evidence and the
    user did not provide explicit filters or pinned documents.
    """

    prompt: str = Field(min_length=1, max_length=6000)
    user: AuthContextDto
    thread_id: str | None = None
    limit: int = Field(default=10, ge=1, le=50)
    model: str | None = Field(default=None, min_length=1, max_length=100)
    debug: bool = False
    context_doc_ids: list[str] = Field(default_factory=list, max_length=50)
    filters: SearchCapabilityFiltersDto | None = None
    filter_mode: Literal["merge", "replace"] = "merge"
    retrieval_purpose: Literal["interactive", "synthesis_evidence"] = "interactive"
    semantic_query: str | None = Field(default=None, min_length=1, max_length=6000)
    relax_inferred_filters: bool = False
