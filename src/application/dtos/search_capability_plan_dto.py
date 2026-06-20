"""Controlled capability plan DTO for Search Level 1."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field, model_validator


class SearchCapabilityFiltersDto(BaseModel):
    """Catalog-backed document, governance, and source filters accepted by Search Level 1.

    The singular fields are parser-friendly aliases. The plural fields are used
    by explicit filter chips and mean OR within the same field. Different fields
    still combine with AND semantics during retrieval.
    """

    topics: list[str] = Field(default_factory=list)
    domain: str | None = None
    domains: list[str] = Field(default_factory=list)
    collection: str | None = None
    collections: list[str] = Field(default_factory=list)
    sensitivity_level: str | None = None
    sensitivity_levels: list[str] = Field(default_factory=list)
    file_type: str | None = None
    file_types: list[str] = Field(default_factory=list)
    compliance_policy: str | None = None
    compliance_policies: list[str] = Field(default_factory=list)
    lifecycle_status: str | None = None
    lifecycle_statuses: list[str] = Field(default_factory=list)
    source_system: str | None = None
    source_systems: list[str] = Field(default_factory=list)
    encryption_method: str | None = None
    encryption_methods: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    legal_hold: bool | None = None
    is_externally_visible: bool | None = None
    review_required: bool | None = None
    free_text: str | None = None


class SearchCapabilityPlanDto(BaseModel):
    """Read-only capability plan inferred from natural language, never query code."""

    intent: str = Field(default="document_search")
    operation: str | None = None
    group_by: str | None = None
    filters: SearchCapabilityFiltersDto = Field(default_factory=SearchCapabilityFiltersDto)
    doc_id: str | None = None
    review_query: str | None = None
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)

    @model_validator(mode="before")
    @classmethod
    def _accept_legacy_flat_filters(cls, data: Any) -> Any:
        """Accept the old flat SearchIntentDto shape at boundaries and tests."""

        if not isinstance(data, dict):
            return data
        filter_keys = {
            "topics",
            "domain",
            "domains",
            "collection",
            "collections",
            "sensitivity_level",
            "sensitivity_levels",
            "file_type",
            "file_types",
            "compliance_policy",
            "compliance_policies",
            "lifecycle_status",
            "lifecycle_statuses",
            "source_system",
            "source_systems",
            "encryption_method",
            "encryption_methods",
            "tags",
            "legal_hold",
            "is_externally_visible",
            "review_required",
            "free_text",
        }
        if "filters" in data:
            return data

        filters = {key: data[key] for key in filter_keys if key in data}
        if not filters:
            return data

        migrated = dict(data)
        migrated["filters"] = filters
        for key in filter_keys:
            migrated.pop(key, None)
        return migrated

    @property
    def topics(self) -> list[str]:
        """Backward-compatible access to nested topic filters."""

        return self.filters.topics

    @property
    def domain(self) -> str | None:
        """Backward-compatible access to the nested domain filter."""

        return self.filters.domain

    @property
    def domains(self) -> list[str]:
        """Access to multi-value domain filters."""

        return self.filters.domains

    @property
    def collection(self) -> str | None:
        """Backward-compatible access to the nested collection filter."""

        return self.filters.collection

    @property
    def collections(self) -> list[str]:
        """Access to multi-value collection filters."""

        return self.filters.collections

    @property
    def sensitivity_level(self) -> str | None:
        """Backward-compatible access to the nested sensitivity filter."""

        return self.filters.sensitivity_level

    @property
    def sensitivity_levels(self) -> list[str]:
        """Access to multi-value sensitivity filters."""

        return self.filters.sensitivity_levels

    @property
    def file_type(self) -> str | None:
        """Backward-compatible access to the nested file type filter."""

        return self.filters.file_type

    @property
    def file_types(self) -> list[str]:
        """Access to multi-value file type filters."""

        return self.filters.file_types

    @property
    def compliance_policy(self) -> str | None:
        """Backward-compatible access to the nested compliance filter."""

        return self.filters.compliance_policy

    @property
    def compliance_policies(self) -> list[str]:
        """Access to multi-value compliance filters."""

        return self.filters.compliance_policies

    @property
    def lifecycle_status(self) -> str | None:
        """Backward-compatible access to the nested lifecycle filter."""

        return self.filters.lifecycle_status

    @property
    def lifecycle_statuses(self) -> list[str]:
        """Access to multi-value lifecycle filters."""

        return self.filters.lifecycle_statuses

    @property
    def source_system(self) -> str | None:
        """Backward-compatible access to the nested source system filter."""

        return self.filters.source_system

    @property
    def source_systems(self) -> list[str]:
        """Access to multi-value source system filters."""

        return self.filters.source_systems

    @property
    def encryption_method(self) -> str | None:
        """Backward-compatible access to the nested encryption method filter."""

        return self.filters.encryption_method

    @property
    def encryption_methods(self) -> list[str]:
        """Access to multi-value encryption method filters."""

        return self.filters.encryption_methods

    @property
    def tags(self) -> list[str]:
        """Backward-compatible access to the nested tag filters."""

        return self.filters.tags

    @property
    def legal_hold(self) -> bool | None:
        """Backward-compatible access to the nested legal hold filter."""

        return self.filters.legal_hold

    @property
    def is_externally_visible(self) -> bool | None:
        """Backward-compatible access to the nested external visibility filter."""

        return self.filters.is_externally_visible

    @property
    def review_required(self) -> bool | None:
        """Backward-compatible access to the nested review-required filter."""

        return self.filters.review_required

    @property
    def free_text(self) -> str | None:
        """Backward-compatible access to the nested free-text signal."""

        return self.filters.free_text


class SearchIntentDto(SearchCapabilityPlanDto):
    """Backward-compatible name for the Search Level 1 capability plan."""
