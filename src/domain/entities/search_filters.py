"""Validated search filters used by domain services."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class SearchFilters:
    """Catalog-backed filters inferred from prompts and explicit chips.

    Singular fields are kept for backward compatibility with the intent parser.
    Plural fields power explicit multi-select filters, using OR semantics within
    the same field and AND semantics across different fields.
    """

    intent: str = "document_search"
    topic_ids: list[str] = field(default_factory=list)
    domain_id: str | None = None
    domain_ids: list[str] = field(default_factory=list)
    collection_id: str | None = None
    collection_ids: list[str] = field(default_factory=list)
    sensitivity_level: str | None = None
    sensitivity_levels: list[str] = field(default_factory=list)
    file_type: str | None = None
    file_types: list[str] = field(default_factory=list)
    compliance_policy: str | None = None
    compliance_policies: list[str] = field(default_factory=list)
    lifecycle_status: str | None = None
    lifecycle_statuses: list[str] = field(default_factory=list)
    source_system: str | None = None
    source_systems: list[str] = field(default_factory=list)
    encryption_method: str | None = None
    encryption_methods: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    legal_hold: bool | None = None
    is_externally_visible: bool | None = None
    review_required: bool | None = None
    free_text: str | None = None
