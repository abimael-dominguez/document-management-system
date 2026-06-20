"""Merge Search Level 2 graph and semantic result DTOs."""

from __future__ import annotations

from src.application.dtos.document_result_dto import DocumentResultDto


class SearchLevel2ResultMerger:
    """Deduplicate L1 and semantic results while preserving safe redaction."""

    def merge(
        self,
        *,
        graph_results: list[DocumentResultDto],
        semantic_results: list[DocumentResultDto],
        limit: int,
    ) -> list[DocumentResultDto]:
        """Return top hybrid results with stable scores and retrieval source labels."""

        merged: dict[str, DocumentResultDto] = {}
        for result in graph_results:
            merged[result.doc_id] = result.model_copy(
                update={"retrieval_sources": self._dedupe([*result.retrieval_sources, "graph"])}
            )
        for result in semantic_results:
            if result.doc_id not in merged:
                merged[result.doc_id] = result.model_copy(
                    update={"retrieval_sources": self._dedupe([*result.retrieval_sources, "semantic"])}
                )
                continue
            current = merged[result.doc_id]
            merged[result.doc_id] = current.model_copy(
                update={
                    "semantic_score": result.semantic_score,
                    "retrieval_sources": self._dedupe([*current.retrieval_sources, "semantic"]),
                }
            )

        rescored = [
            result.model_copy(update={"hybrid_score": self._hybrid_score(result)})
            for result in merged.values()
        ]
        return sorted(
            rescored,
            key=lambda result: (
                result.hybrid_score or 0,
                result.semantic_score or 0,
                result.query_match_score or 0,
                result.rank_score,
                result.title_content_match_score or 0,
                result.last_modified_at or "",
                result.doc_id,
            ),
            reverse=True,
        )[:limit]

    def _hybrid_score(self, result: DocumentResultDto) -> float:
        semantic = result.semantic_score or 0.0
        query = result.query_match_score or 0.0
        quality = result.title_content_match_score or 0.0
        graph_rank = min(max(result.rank_score, 0.0), 100.0) / 100.0
        score = semantic * 0.45 + query * 0.25 + quality * 0.15 + graph_rank * 0.15
        if "graph" in result.retrieval_sources and "semantic" in result.retrieval_sources:
            score += 0.05
        return round(min(score, 1.0), 4)

    def _dedupe(self, values: list[str]) -> list[str]:
        deduped: list[str] = []
        for value in values:
            if value and value not in deduped:
                deduped.append(value)
        return deduped
