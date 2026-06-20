"""Document result returned by search and detail endpoints."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class AccessDecisionDto(BaseModel):
    """Effective access decision exposed for audit-friendly responses.

    Override evidence is safe to show to the requester after access is granted:
    it explains status, expiry and audit identifiers without exposing protected
    document content.
    """

    decision: str
    reason: str
    access_level: str | None = None
    override_id: str | None = None
    override_type: str | None = None
    request_id: str | None = None
    request_status: str | None = None
    valid_from: str | None = None
    valid_until: str | None = None
    approved_by: str | None = None
    audit_id: str | None = None
    approval_mode: str | None = None


class PersonRefDto(BaseModel):
    """Person identity shown in document context."""

    person_id: str
    name: str | None = None
    email: str | None = None
    role: str | None = None


class DocumentResultDto(BaseModel):
    """Search/detail document metadata returned to the frontend.

    Search responses may include redacted blocked hits. Those hits keep only
    allowlisted discovery metadata needed to decide whether to request access:
    title, file type, version, dates, rank, query match, document quality,
    sensitivity, domain, collection, compliance, responsible area, and topics.
    Protected content fields such as summaries, URLs, source paths, extra
    metadata, reviews, and people remain empty, and detail endpoints still
    enforce ABAC with HTTP 403.
    """

    doc_id: str
    title: str
    abstract: str | None = None
    file_name: str | None = None
    url: str | None = None
    file_type: str | None = None
    version: str | None = None
    domain_id: str | None = None
    domain_name: str | None = None
    department_id: str | None = None
    department_name: str | None = None
    collection_id: str | None = None
    collection_name: str | None = None
    sensitivity_level: str | None = None
    compliance_policy: str | None = None
    lifecycle_status: str | None = None
    legal_hold: bool | str | None = None
    is_externally_visible: bool | str | None = None
    review_required: bool | str | None = None
    source_system: str | None = None
    source_path: str | None = None
    encryption_method: str | None = None
    tags: list[str] = Field(default_factory=list)
    metadata_extra: dict[str, Any] = Field(default_factory=dict)
    query_match_score: float | None = None
    semantic_score: float | None = None
    hybrid_score: float | None = None
    retrieval_sources: list[str] = Field(default_factory=list)
    title_content_match_score: float | None = None
    created_at: str | None = None
    last_modified_at: str | None = None
    view_count: int | None = None
    avg_rating: float | None = None
    review_count: int | None = None
    topics: list[dict[str, str | None]] = Field(default_factory=list)
    owners: list[PersonRefDto] = Field(default_factory=list)
    authors: list[PersonRefDto] = Field(default_factory=list)
    rank_score: float = 0.0
    access: AccessDecisionDto
    is_redacted: bool = False
