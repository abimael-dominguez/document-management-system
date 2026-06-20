"""Build safe Search Level 2 evidence packets for synthesis-oriented features."""

from __future__ import annotations

from typing import Any

from src.application.dtos.document_result_dto import DocumentResultDto
from src.application.dtos.search_level2_evidence_dto import (
    SearchLevel2EvidenceCitationDto,
    SearchLevel2EvidenceDocumentDto,
    SearchLevel2EvidencePacketDto,
)
from src.application.dtos.search_response_dto import SearchResponseDto


class SearchLevel2EvidencePacketBuilder:
    """Translate SL2 results into an allowlisted evidence contract.

    The builder is intentionally independent from infrastructure and prompt
    generation. It preserves enough metadata for professional citations and
    governance while redacting blocked-document content before SL3 exists.
    """

    _SAFE_METADATA_FIELDS = (
        "file_type",
        "version",
        "domain_name",
        "department_name",
        "collection_name",
        "sensitivity_level",
        "compliance_policy",
        "lifecycle_status",
        "source_system",
        "encryption_method",
        "created_at",
        "last_modified_at",
    )

    def build(
        self,
        *,
        response: SearchResponseDto,
        prompt: str,
    ) -> SearchLevel2EvidencePacketDto:
        """Return a safe packet of citations, visible evidence, and redacted hits."""

        citations: list[SearchLevel2EvidenceCitationDto] = []
        visible_documents: list[SearchLevel2EvidenceDocumentDto] = []
        redacted_documents: list[SearchLevel2EvidenceDocumentDto] = []

        for index, result in enumerate(response.results, start=1):
            citation_id = self._citation_id(result=result, index=index)
            citations.append(
                SearchLevel2EvidenceCitationDto(
                    citation_id=citation_id,
                    doc_id=result.doc_id,
                    title=result.title,
                    is_redacted=result.is_redacted,
                    access_decision=result.access.decision,
                )
            )
            evidence = SearchLevel2EvidenceDocumentDto(
                citation_id=citation_id,
                doc_id=result.doc_id,
                title=result.title,
                allowed_for_synthesis=not result.is_redacted,
                is_redacted=result.is_redacted,
                safe_summary=self._safe_summary(result),
                safe_metadata=self._safe_metadata(result),
                scores=self._scores(result),
                retrieval_sources=list(result.retrieval_sources),
            )
            if result.is_redacted:
                redacted_documents.append(evidence)
            else:
                visible_documents.append(evidence)

        return SearchLevel2EvidencePacketDto(
            thread_id=response.thread_id,
            audit_id=response.audit_id,
            prompt=prompt,
            answer_type=response.answer_type,
            model_used=response.model_used,
            fallback_strategy=response.fallback_strategy,
            applied_filters=dict(response.applied_filters),
            citations=citations,
            visible_documents=visible_documents,
            redacted_documents=redacted_documents,
        )

    def _citation_id(self, *, result: DocumentResultDto, index: int) -> str:
        if result.doc_id:
            return result.doc_id
        return f"DOC_REF_{index}"

    def _safe_summary(self, result: DocumentResultDto) -> str | None:
        if result.is_redacted:
            return None
        return result.abstract

    def _safe_metadata(self, result: DocumentResultDto) -> dict[str, Any]:
        metadata = {
            field: getattr(result, field)
            for field in self._SAFE_METADATA_FIELDS
            if getattr(result, field) is not None
        }
        metadata["topics"] = [
            topic.get("topic_name")
            for topic in result.topics
            if topic.get("topic_name")
        ]
        return metadata

    def _scores(self, result: DocumentResultDto) -> dict[str, float | None]:
        return {
            "rank_score": result.rank_score,
            "query_match_score": result.query_match_score,
            "semantic_score": result.semantic_score,
            "hybrid_score": result.hybrid_score,
            "quality_score": result.title_content_match_score,
        }
