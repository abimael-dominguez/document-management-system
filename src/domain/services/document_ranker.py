"""Deterministic ranking for Search Level 1 document search."""

from __future__ import annotations

from dataclasses import replace

from src.domain.entities.document_candidate import DocumentCandidate
from src.domain.entities.search_filters import SearchFilters


class DocumentRanker:
    """Rank document candidates using graph metadata and usage signals."""

    def rank(
        self,
        candidates: list[DocumentCandidate],
        filters: SearchFilters,
    ) -> list[DocumentCandidate]:
        """Return allowed or redacted candidates ordered by deterministic relevance score."""

        scored = [replace(candidate, rank_score=self._score(candidate, filters)) for candidate in candidates]
        return sorted(
            scored,
            key=lambda candidate: (
                candidate.rank_score,
                candidate.query_match_score or 0,
                candidate.title_content_match_score or 0,
                candidate.last_modified_at or "",
                candidate.doc_id,
            ),
            reverse=True,
        )

    def _score(self, candidate: DocumentCandidate, filters: SearchFilters) -> float:
        topic_ids = {topic.topic_id for topic in candidate.topics}
        requested_topics = set(filters.topic_ids)
        shared_topics = len(topic_ids.intersection(requested_topics))
        score = shared_topics * 20.0

        domain_ids = self._combined_values(filters.domain_id, filters.domain_ids)
        collection_ids = self._combined_values(filters.collection_id, filters.collection_ids)
        sensitivity_levels = self._combined_values(filters.sensitivity_level, filters.sensitivity_levels)

        if domain_ids and candidate.domain_id in domain_ids:
            score += 12.0
        if collection_ids and candidate.collection_id in collection_ids:
            score += 8.0
        if sensitivity_levels and candidate.sensitivity_level in sensitivity_levels:
            score += 4.0
        if candidate.query_match_score is not None:
            score += candidate.query_match_score * 30.0
        if candidate.title_content_match_score is not None:
            score += candidate.title_content_match_score * 10.0
        if candidate.avg_rating is not None:
            score += candidate.avg_rating
        if candidate.review_count:
            score += min(candidate.review_count, 10) * 0.5
        if candidate.view_count:
            score += min(candidate.view_count, 500) / 100.0
        return round(score, 4)

    def _combined_values(self, singular: str | None, values: list[str]) -> list[str]:
        combined: list[str] = []
        for value in [singular, *values]:
            if value and value not in combined:
                combined.append(value)
        return combined
