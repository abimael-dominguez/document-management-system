"""Debug DTOs for controlled Search Level 1 search diagnostics."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class SearchDebugQueryDto(BaseModel):
    """Provider-neutral query template and parameters used by one retrieval step."""

    query_name: str
    query_language: str
    query_code: str
    parameters: dict[str, Any] = Field(default_factory=dict)


class SearchExplainPlanDto(BaseModel):
    """Human-readable explanation of the capability selected by the planner."""

    capability: str
    answer_type: str
    operation: str | None = None
    group_by: str | None = None
    filters: dict[str, Any] = Field(default_factory=dict)
    context_doc_ids: list[str] = Field(default_factory=list)
    query_strategy: str
    safety: list[str] = Field(default_factory=list)
    execution_steps: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class SearchDebugDto(BaseModel):
    """Optional response block for local debugging and demo analysis.

    ``retrieval_purpose`` explains whether the request was handled as normal
    interactive search or as internal evidence retrieval for SL3 synthesis. It
    is safe to expose in debug because it contains no protected document text,
    vectors, paths, or permission details beyond the execution mode.
    """

    prompt: str
    selected_model: str
    fallback_strategy: str
    retrieval_purpose: str = "interactive"
    explain_plan: SearchExplainPlanDto | None = None
    executed_query: SearchDebugQueryDto
    attempted_queries: list[SearchDebugQueryDto] = Field(default_factory=list)
    trace_steps: list[str] = Field(default_factory=list)
