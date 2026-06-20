"""Tests for safe Search Level 2 evidence packet construction."""

from __future__ import annotations

import unittest

from src.application.dtos.document_result_dto import AccessDecisionDto, DocumentResultDto
from src.application.dtos.search_intent_dto import SearchIntentDto
from src.application.dtos.search_response_dto import SearchResponseDto
from src.application.services.search_level2_evidence_packet_builder import (
    SearchLevel2EvidencePacketBuilder,
)


class SearchLevel2EvidencePacketBuilderTest(unittest.TestCase):
    """Verify SL2 evidence packets are useful for SL3 without leaking content."""

    def test_visible_documents_keep_summary_and_citation_metadata(self) -> None:
        response = self._response(
            results=[
                DocumentResultDto(
                    doc_id="DOC_VISIBLE",
                    title="Visible document",
                    abstract="Safe summary for synthesis.",
                    url="https://example.test/doc",
                    file_type="PDF",
                    domain_name="Cuentas y TDD",
                    collection_name="Collection: Blue",
                    sensitivity_level="Internal",
                    topics=[{"topic_id": "T1", "topic_name": "Comisiones"}],
                    query_match_score=0.8,
                    semantic_score=0.9,
                    hybrid_score=0.85,
                    title_content_match_score=0.7,
                    rank_score=80,
                    retrieval_sources=["graph", "semantic"],
                    access=AccessDecisionDto(
                        decision="ALLOWED_BY_DIRECT_ACCESS",
                        reason="Direct access.",
                        access_level="READ",
                    ),
                )
            ]
        )

        packet = SearchLevel2EvidencePacketBuilder().build(
            response=response,
            prompt="costos de cuenta",
        )

        self.assertEqual(packet.prompt, "costos de cuenta")
        self.assertEqual(packet.citations[0].citation_id, "DOC_VISIBLE")
        self.assertEqual(packet.visible_documents[0].safe_summary, "Safe summary for synthesis.")
        self.assertEqual(packet.visible_documents[0].safe_metadata["domain_name"], "Cuentas y TDD")
        self.assertEqual(packet.visible_documents[0].safe_metadata["topics"], ["Comisiones"])
        self.assertEqual(packet.visible_documents[0].scores["semantic_score"], 0.9)
        self.assertEqual(packet.visible_documents[0].retrieval_sources, ["graph", "semantic"])

    def test_redacted_documents_never_keep_content_or_unsafe_fields(self) -> None:
        response = self._response(
            results=[
                DocumentResultDto(
                    doc_id="DOC_BLOCKED",
                    title="Blocked document",
                    abstract="Protected summary must not appear.",
                    url="https://example.test/protected",
                    source_path="/protected/path",
                    metadata_extra={"source_content_id": "secret"},
                    file_type="PDF",
                    domain_name="Tarjetas TdC",
                    sensitivity_level="Confidential",
                    topics=[{"topic_id": "T2", "topic_name": "Viajes"}],
                    semantic_score=0.76,
                    hybrid_score=0.57,
                    title_content_match_score=0.98,
                    rank_score=22,
                    is_redacted=True,
                    access=AccessDecisionDto(
                        decision="DENIED_BY_ORG_POLICY",
                        reason="Blocked by policy.",
                    ),
                )
            ]
        )

        packet = SearchLevel2EvidencePacketBuilder().build(
            response=response,
            prompt="tarjetas con viajes",
        )

        redacted = packet.redacted_documents[0]
        self.assertFalse(redacted.allowed_for_synthesis)
        self.assertIsNone(redacted.safe_summary)
        self.assertEqual(redacted.safe_metadata["domain_name"], "Tarjetas TdC")
        self.assertNotIn("url", redacted.safe_metadata)
        self.assertNotIn("source_path", redacted.safe_metadata)
        self.assertNotIn("metadata_extra", redacted.safe_metadata)
        self.assertEqual(packet.citations[0].access_decision, "DENIED_BY_ORG_POLICY")

    def _response(self, *, results: list[DocumentResultDto]) -> SearchResponseDto:
        return SearchResponseDto(
            thread_id="thread_test",
            interpreted_intent=SearchIntentDto(
                intent="document_search",
                free_text="prompt",
            ),
            answer_type="documents",
            results=results,
            applied_filters={"domain": "test"},
            fallback_strategy="hybrid_graph_semantic",
            model_used="gpt-4.1",
            audit_id="audit_test",
        )


if __name__ == "__main__":
    unittest.main()
