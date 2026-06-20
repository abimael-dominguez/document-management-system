"""Safe evidence contract for Search Level 2 synthesis consumers.

Search Level 3 should synthesize from an explicit, allowlisted evidence packet
instead of reusing frontend result cards or raw graph rows. These DTOs keep SL2
retrieval explainable while preventing protected text, vectors, source paths, or
raw metadata from crossing into generation workflows.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class SearchLevel2EvidenceCitationDto(BaseModel):
    """Stable document reference that can be rendered as a clickable citation."""

    citation_id: str
    doc_id: str
    title: str
    is_redacted: bool = False
    access_decision: str | None = None


class SearchLevel2EvidenceDocumentDto(BaseModel):
    """One document-shaped evidence item safe for downstream synthesis."""

    citation_id: str
    doc_id: str
    title: str
    allowed_for_synthesis: bool
    is_redacted: bool = False
    safe_summary: str | None = None
    safe_metadata: dict[str, Any] = Field(default_factory=dict)
    scores: dict[str, float | None] = Field(default_factory=dict)
    retrieval_sources: list[str] = Field(default_factory=list)


class SearchLevel2EvidencePacketDto(BaseModel):
    """SL2 retrieval output normalized for future SL3 answer generation."""

    thread_id: str
    audit_id: str
    prompt: str
    answer_type: str
    model_used: str | None = None
    fallback_strategy: str = "none"
    result_reason: str | None = None
    applied_filters: dict[str, Any] = Field(default_factory=dict)
    citations: list[SearchLevel2EvidenceCitationDto] = Field(default_factory=list)
    visible_documents: list[SearchLevel2EvidenceDocumentDto] = Field(default_factory=list)
    redacted_documents: list[SearchLevel2EvidenceDocumentDto] = Field(default_factory=list)
