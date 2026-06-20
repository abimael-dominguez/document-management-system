"""Build Search Level 2 semantic filters from normalized L1 responses."""

from __future__ import annotations

from src.application.dtos.search_capability_plan_dto import SearchCapabilityFiltersDto
from src.application.dtos.search_response_dto import SearchResponseDto
from src.domain.entities.search_filters import SearchFilters


class SearchLevel2FilterFactory:
    """Convert validated L1 output into safe vector-search filters.

    Search Level 2 treats model-inferred topics and tags as ranking signals, not
    hard semantic filters. User-selected topic/tag chips remain strict filters.
    This keeps semantic retrieval broad enough for paraphrases while preserving
    explicit catalog constraints.
    """

    def from_level1_response(
        self,
        *,
        response: SearchResponseDto,
        explicit_filters: SearchCapabilityFiltersDto | None = None,
    ) -> SearchFilters:
        """Return controlled filters for vector retrieval."""

        intent = response.interpreted_intent
        filters = intent.filters
        explicit_topics = list(explicit_filters.topics) if explicit_filters else []
        explicit_tags = list(explicit_filters.tags) if explicit_filters else []
        return SearchFilters(
            intent=intent.intent,
            topic_ids=explicit_topics,
            domain_id=filters.domain,
            domain_ids=list(filters.domains),
            collection_id=filters.collection,
            collection_ids=list(filters.collections),
            sensitivity_level=filters.sensitivity_level,
            sensitivity_levels=list(filters.sensitivity_levels),
            file_type=filters.file_type,
            file_types=list(filters.file_types),
            compliance_policy=filters.compliance_policy,
            compliance_policies=list(filters.compliance_policies),
            lifecycle_status=filters.lifecycle_status,
            lifecycle_statuses=list(filters.lifecycle_statuses),
            source_system=filters.source_system,
            source_systems=list(filters.source_systems),
            encryption_method=filters.encryption_method,
            encryption_methods=list(filters.encryption_methods),
            tags=explicit_tags,
            legal_hold=filters.legal_hold,
            is_externally_visible=filters.is_externally_visible,
            review_required=filters.review_required,
            free_text=filters.free_text,
        )
