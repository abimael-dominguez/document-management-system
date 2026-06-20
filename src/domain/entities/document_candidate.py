"""Document candidate returned by controlled graph retrieval."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from src.domain.entities.access_decision import AccessDecision
from src.domain.entities.access_facts import AccessFacts
from src.domain.entities.topic_ref import TopicRef


@dataclass(frozen=True)
class DocumentCandidate:
    """Searchable document metadata plus graph-derived relevance, access, and source facts."""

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
    tags: list[str] = field(default_factory=list)
    metadata_extra: dict[str, Any] = field(default_factory=dict)
    query_match_score: float | None = None
    semantic_score: float | None = None
    hybrid_score: float | None = None
    retrieval_sources: list[str] = field(default_factory=list)
    title_content_match_score: float | None = None
    created_at: str | None = None
    last_modified_at: str | None = None
    view_count: int | None = None
    avg_rating: float | None = None
    review_count: int | None = None
    topics: list[TopicRef] = field(default_factory=list)
    owners: list[dict[str, str | None]] = field(default_factory=list)
    authors: list[dict[str, str | None]] = field(default_factory=list)
    access_facts: AccessFacts = field(default_factory=AccessFacts)
    access_decision: AccessDecision | None = None
    rank_score: float = 0.0

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "topics",
            [
                item
                if isinstance(item, TopicRef)
                else TopicRef(
                    topic_id=item["topic_id"],
                    topic_name=item.get("topic_name"),
                    topic_slug=item.get("topic_slug"),
                )
                for item in self.topics
            ],
        )
        object.__setattr__(self, "tags", [str(item) for item in self.tags if str(item).strip()])
        object.__setattr__(
            self,
            "retrieval_sources",
            [str(item) for item in self.retrieval_sources if str(item).strip()],
        )
