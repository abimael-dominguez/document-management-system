"""Deterministic text coverage policy for Search Level 1."""

from __future__ import annotations

from dataclasses import replace
from typing import Any
import re
import unicodedata

from src.domain.entities.document_candidate import DocumentCandidate
from src.domain.entities.search_filters import SearchFilters


class TextRelevancePolicy:
    """Apply auditable Soft AND coverage before Search Level 1 ranking.

    The policy is intentionally deterministic: it uses normalized prompt terms
    and searchable document metadata, never protected document content.
    """

    def apply(
        self,
        *,
        candidates: list[DocumentCandidate],
        filters: SearchFilters,
    ) -> tuple[list[DocumentCandidate], dict[str, Any] | None]:
        """Return candidates that satisfy the configured free-text coverage policy."""

        effective_terms = self.effective_terms(filters.free_text)
        if not effective_terms:
            return candidates, None
        if self.has_structured_catalog_filters(filters):
            return [
                replace(candidate, query_match_score=None)
                for candidate in candidates
            ], {
                "applied": False,
                "policy": "soft_and",
                "effective_terms": effective_terms,
                "skip_reason": "structured_catalog_filters_present",
                "candidate_count_before": len(candidates),
                "candidate_count_after": len(candidates),
                "dropped_by_coverage": 0,
            }

        required_terms, min_coverage = self.coverage_policy(len(effective_terms))
        filtered: list[DocumentCandidate] = []
        for candidate in candidates:
            text_scope = self.candidate_text_scope(candidate)
            matched_terms = [
                term
                for term in effective_terms
                if any(variant in text_scope for variant in [term, *self.singular_terms(term)])
            ]
            matched_count = len(matched_terms)
            coverage = matched_count / len(effective_terms) if effective_terms else 0.0
            candidate_with_score = replace(candidate, query_match_score=round(coverage, 4))
            if matched_count >= required_terms and coverage >= min_coverage:
                filtered.append(candidate_with_score)

        debug_payload: dict[str, Any] = {
            "applied": True,
            "policy": "soft_and",
            "effective_terms": effective_terms,
            "required_terms": required_terms,
            "minimum_coverage": min_coverage,
            "candidate_count_before": len(candidates),
            "candidate_count_after": len(filtered),
            "dropped_by_coverage": len(candidates) - len(filtered),
        }
        if not filtered:
            debug_payload["no_results_reason"] = "low_text_coverage"
        return filtered, debug_payload

    def has_structured_catalog_filters(self, filters: SearchFilters) -> bool:
        """Return true when catalog filters already provide deterministic retrieval intent.

        Free-text coverage is a precision guard for broad textual searches. It
        should not turn validated catalog searches such as "documents in domain
        Tarjetas TdC" into no-results just because the prompt contains generic
        words that are not expected to appear verbatim in every document.
        """

        return any(
            [
                bool(filters.domain_id or filters.domain_ids),
                bool(filters.collection_id or filters.collection_ids),
                bool(filters.sensitivity_level or filters.sensitivity_levels),
                bool(filters.file_type or filters.file_types),
                bool(filters.compliance_policy or filters.compliance_policies),
                bool(filters.lifecycle_status or filters.lifecycle_statuses),
                bool(filters.source_system or filters.source_systems),
                bool(filters.encryption_method or filters.encryption_methods),
                bool(filters.tags),
                filters.legal_hold is not None,
                filters.is_externally_visible is not None,
                filters.review_required is not None,
            ]
        )

    def effective_terms(self, free_text: str | None) -> list[str]:
        """Extract useful normalized terms from the user's free-text prompt."""

        if not free_text:
            return []
        stopwords = {
            "buscar",
            "busca",
            "documento",
            "documentos",
            "muestra",
            "muestrame",
            "sobre",
            "para",
            "con",
            "del",
            "los",
            "las",
            "una",
            "unos",
            "unas",
            "que",
            "por",
            "and",
            "the",
            "with",
            "from",
            "this",
            "that",
        }
        terms: list[str] = []
        for term in re.findall(r"\w+", self._catalog_key(free_text)):
            if len(term) < 4 or term in stopwords:
                continue
            if term not in terms:
                terms.append(term)
        return terms[:8]

    def singular_terms(self, term: str) -> list[str]:
        """Return conservative singular variants for Spanish/English plurals."""

        variants: list[str] = []
        if term.endswith("s") and len(term) > 4:
            variants.append(term[:-1])
        if term.endswith("es") and len(term) > 5:
            variants.append(term[:-2])
        deduped: list[str] = []
        for variant in variants:
            if len(variant) >= 4 and variant not in deduped:
                deduped.append(variant)
        return deduped

    def coverage_policy(self, term_count: int) -> tuple[int, float]:
        """Return the minimum matching terms and coverage ratio for a prompt."""

        if term_count <= 1:
            return 1, 1.0
        if term_count == 2:
            return 2, 1.0
        if term_count == 3:
            return 2, 0.6
        return 2, 0.5

    def candidate_text_scope(self, candidate: DocumentCandidate) -> str:
        """Build the safe searchable text scope used for coverage checks."""

        topic_fragments = [
            " ".join(
                fragment
                for fragment in [topic.topic_name, topic.topic_slug, topic.topic_id]
                if fragment
            )
            for topic in candidate.topics
        ]
        values: list[str] = [
            candidate.title,
            candidate.file_name or "",
            candidate.abstract or "",
            candidate.source_path or "",
            " ".join(candidate.tags),
            " ".join(topic_fragments),
        ]
        normalized = " ".join(self._catalog_key(value) for value in values if value)
        return f" {normalized} "

    def _catalog_key(self, value: str) -> str:
        without_accents = "".join(
            char
            for char in unicodedata.normalize("NFKD", value)
            if not unicodedata.combining(char)
        )
        normalized = "".join(
            char if char.isalnum() else " "
            for char in without_accents.lower()
        ).strip()
        return " ".join(normalized.split())
