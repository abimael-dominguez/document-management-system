"""Pydantic contract for data/input/source_dummy_sample_v2.json."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PersonProfile(StrictModel):
    name: str = ""
    email: str = ""
    role: str = ""
    organization_area: str = ""
    organization_unit: str = ""
    organization_subunit: str = ""


class PersonRef(StrictModel):
    person_id: str
    name: str = ""
    email: str = ""


class AccessEntry(PersonRef):
    access_level: str


class Domain(StrictModel):
    domain_id: str
    domain_name: str


class Department(StrictModel):
    dept_id: str
    dept_name: str


class CollectionRef(StrictModel):
    collection_id: str
    collection_name: str


class Topic(StrictModel):
    topic_id: str
    topic_name: str


class ReviewTopic(StrictModel):
    review_topic_id: str
    topic_name: str
    topic_type: str = "theme"


class ReviewSummary(StrictModel):
    summary_id: str
    summary_text: str
    generated_at: str
    source: str = "batch"
    status: str = "ready"
    model_version: str = ""


class ReviewVote(StrictModel):
    vote_id: str
    voter: PersonRef
    is_helpful: str | bool | None = None
    vote_value: str | None = None
    voted_at: str
    updated_at: str | None = None


class Review(StrictModel):
    review_id: str
    reviewer: PersonRef
    rating: str | float | int
    review_text: str
    reviewed_at: str
    votes: list[ReviewVote] = Field(default_factory=list)
    updated_at: str | None = None
    review_source: str = "human"
    review_status: str = "active"
    topics: list[ReviewTopic] = Field(default_factory=list)


class OrgAccessPolicy(StrictModel):
    org_id: str
    org_level: str
    policy: str


class Document(StrictModel):
    """Source document contract, including optional extended metadata fields."""

    doc_id: str
    title: str
    file_name: str
    abstract: str
    created_at: str
    last_modified_at: str
    file_type: str
    file_size_bytes: str | int
    version: str
    sensitivity_level: str
    view_count: str | int
    marked_for_deletion: str | bool
    retention_days_remaining: str | int
    image_count: str | int
    title_content_match_score: str | float
    compliance_policy: str
    url: str
    word_count: str | int
    language: str
    has_pii: str | bool
    is_scanned: str | bool
    lifecycle_status: str | None = None
    legal_hold: str | bool | None = None
    is_externally_visible: str | bool | None = None
    review_required: str | bool | None = None
    source_system: str | None = None
    source_path: str | None = None
    encryption_method: str | None = None
    tags: list[str] = Field(default_factory=list)
    metadata_extra: dict[str, Any] = Field(default_factory=dict)
    authors: list[PersonRef] = Field(default_factory=list)
    access: list[AccessEntry] = Field(default_factory=list)
    domain: Domain
    department: Department
    collection: CollectionRef | None = None
    topics: list[Topic] = Field(default_factory=list)
    reviews: list[Review] = Field(default_factory=list)
    review_summary: ReviewSummary | None = None
    references: list[str] = Field(default_factory=list)
    previous_version: str | None = None
    org_access_policies: list[OrgAccessPolicy] = Field(default_factory=list)
    owners: list[PersonRef] = Field(default_factory=list)


class AccessOverride(StrictModel):
    """Temporary approved access exception loaded from source data.

    Static source overrides and runtime requests use the same ABAC shape:
    reason, approver, valid_from, valid_until and override_type. Runtime
    self-service requests use JUSTIFIED_ACCESS_REQUEST and are persisted by the
    API, not required in source_dummy_sample_v2.json.
    """

    override_id: str
    person_id: str
    doc_id: str
    override_type: str
    access_level: str
    reason: str
    approved_by: str
    valid_from: str
    valid_until: str
    active: str | bool


class SourceDataset(StrictModel):
    version: str
    persons: dict[str, PersonProfile] = Field(default_factory=dict)
    access_overrides: list[AccessOverride] = Field(default_factory=list)
    documents: list[Document]


def validate_source_contract(payload: dict[str, Any]) -> SourceDataset:
    """Validate raw JSON against the strict source dataset schema."""

    return SourceDataset.model_validate(payload)
