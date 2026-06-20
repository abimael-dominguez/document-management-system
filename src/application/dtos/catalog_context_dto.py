"""Catalog context used by the search parser and frontend."""

from __future__ import annotations

from pydantic import BaseModel, Field


class TopicCatalogItemDto(BaseModel):
    """Topic value available for controlled search."""

    topic_id: str
    topic_name: str
    topic_slug: str | None = None


class DomainCatalogItemDto(BaseModel):
    """Domain value available for controlled search."""

    domain_id: str
    domain_name: str


class CollectionCatalogItemDto(BaseModel):
    """Collection value available for controlled search."""

    collection_id: str
    collection_name: str


class DepartmentCatalogItemDto(BaseModel):
    """Department value available for controlled search."""

    dept_id: str
    dept_name: str


class CatalogContextDto(BaseModel):
    """Allowed values sent to the LLM parser and frontend, including metadata filters."""

    intents: list[str] = Field(
        default_factory=lambda: [
            "document_search",
            "document_analytics",
            "related_recommendations",
            "guided_limit",
            "blocked_intent",
        ]
    )
    topics: list[TopicCatalogItemDto] = Field(default_factory=list)
    domains: list[DomainCatalogItemDto] = Field(default_factory=list)
    collections: list[CollectionCatalogItemDto] = Field(default_factory=list)
    departments: list[DepartmentCatalogItemDto] = Field(default_factory=list)
    sensitivity_levels: list[str] = Field(default_factory=list)
    file_types: list[str] = Field(default_factory=list)
    compliance_policies: list[str] = Field(default_factory=list)
    lifecycle_statuses: list[str] = Field(default_factory=list)
    source_systems: list[str] = Field(default_factory=list)
    encryption_methods: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
