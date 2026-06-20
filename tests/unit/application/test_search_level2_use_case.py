"""Tests for Search Level 2 hybrid GraphRAG orchestration."""

from __future__ import annotations

import unittest

from src.application.dtos.auth_context_dto import AuthContextDto
from src.application.dtos.document_result_dto import AccessDecisionDto, DocumentResultDto
from src.application.dtos.search_debug_dto import SearchDebugDto, SearchDebugQueryDto
from src.application.dtos.search_intent_dto import SearchCapabilityFiltersDto, SearchIntentDto
from src.application.dtos.search_request_dto import SearchRequestDto
from src.application.dtos.search_response_dto import SearchAggregateDto, SearchAggregateRowDto, SearchResponseDto
from src.application.interfaces.audit_logger import AuditLogger
from src.application.interfaces.document_repository import DocumentRepository
from src.application.interfaces.embedding_provider import EmbeddingProvider
from src.application.interfaces.search_level1_workflow import SearchLevel1Workflow
from src.application.interfaces.search_level2_semantic_repository import SearchLevel2SemanticRepository
from src.application.mappers.document_result_mapper import DocumentResultMapper
from src.application.services.search_level2_filter_factory import SearchLevel2FilterFactory
from src.application.services.search_level2_result_merger import SearchLevel2ResultMerger
from src.domain.entities.access_facts import AccessFacts
from src.domain.entities.document_candidate import DocumentCandidate
from src.domain.entities.search_filters import SearchFilters
from src.domain.entities.user_context import UserContext
from src.domain.services.access_policy_service import AccessPolicyService
from src.domain.services.intent_security_service import IntentSecurityService
from src.domain.services.text_relevance_policy import TextRelevancePolicy
from src.infrastructure.adapters.langgraph_search_level2_workflow import LangGraphSearchLevel2Workflow


class FakeSearchLevel1Workflow(SearchLevel1Workflow):
    """Return a stable Search Level 1 baseline response."""

    def __init__(
        self,
        *,
        answer_type: str = "documents",
        intent: str = "document_search",
        no_results: bool = False,
        domain: str | None = None,
    ) -> None:
        self.answer_type = answer_type
        self.intent = intent
        self.no_results = no_results
        self.domain = domain
        self.received_request: SearchRequestDto | None = None

    def run(self, *, request: SearchRequestDto) -> SearchResponseDto:
        self.received_request = request
        effective_answer_type = self.answer_type
        effective_intent = self.intent
        if (
            request.retrieval_purpose == "synthesis_evidence"
            and self.answer_type == "aggregate"
        ):
            effective_answer_type = "documents"
            effective_intent = "document_search"
        is_aggregate = effective_answer_type == "aggregate"
        has_document_results = not is_aggregate and not self.no_results
        return SearchResponseDto(
            thread_id=request.thread_id or "thread_test",
            interpreted_intent=SearchIntentDto(
                intent=effective_intent,
                free_text=request.prompt,
                filters=SearchCapabilityFiltersDto(domain=self.domain, free_text=request.prompt),
            ),
            answer_type=effective_answer_type,
            results=[] if not has_document_results else [
                DocumentResultDto(
                    doc_id="DOC_GRAPH",
                    title="Graph result",
                    query_match_score=0.8,
                    title_content_match_score=0.7,
                    rank_score=50,
                    access=AccessDecisionDto(
                        decision="ALLOWED_BY_DIRECT_ACCESS",
                        reason="Direct person access grants access.",
                        access_level="READ",
                    ),
                )
            ],
            aggregate=SearchAggregateDto(
                title="Distribución de documentos por dominio",
                summary="3 documentos visibles. 2 documentos adicionales fueron bloqueados por política.",
                operation="breakdown",
                group_by="domain",
                total_visible=3,
                rows=[
                    SearchAggregateRowDto(
                        key="DOM1",
                        label="Dominio 1",
                        value=3,
                        blocked_by_policy_count=2,
                    )
                ],
            ) if is_aggregate else None,
            applied_filters={},
            blocked_by_policy_count=2 if is_aggregate else 0,
            model_used=request.model or "gpt-4.1",
            debug=SearchDebugDto(
                prompt=request.prompt,
                selected_model=request.model or "gpt-4.1",
                fallback_strategy="none",
                executed_query=SearchDebugQueryDto(
                    query_name="level1",
                    query_language="cypher",
                    query_code="MATCH (d:Document)",
                    parameters={},
                ),
                attempted_queries=[],
            ),
            audit_id="audit_l1",
        )


class FakeEmbeddingProvider(EmbeddingProvider):
    """Embedding provider fake that can optionally fail."""

    def __init__(self, *, fail: bool = False) -> None:
        self.fail = fail
        self.received_texts: list[str] = []

    def embed_text(self, *, text: str, model: str, dimensions: int) -> list[float]:
        self.received_texts.append(text)
        if self.fail:
            raise RuntimeError("embedding unavailable")
        return [0.1] * dimensions


class FakeDocumentRepository(DocumentRepository):
    """Minimal document repository for Search Level 2 tests."""

    def get_user_context(self, *, person_id: str) -> UserContext | None:
        return UserContext(person_id=person_id, organization_unit="DATA")

    def search_candidates(self, *, filters: SearchFilters, user: UserContext, limit: int):
        return []

    def describe_search_query(self, *, filters: SearchFilters, user: UserContext, limit: int):
        return SearchDebugQueryDto(query_name="unused", query_language="cypher", query_code="MATCH", parameters={})

    def get_document(self, *, doc_id: str, user: UserContext):
        return None


class FakeSemanticRepository(SearchLevel2SemanticRepository):
    """Semantic repository fake that returns one allowed and one blocked candidate."""

    def __init__(
        self,
        *,
        fail: bool = False,
        no_candidates: bool = False,
        weak_candidate: bool = False,
        partial_anchor_candidate: bool = False,
    ) -> None:
        self.fail = fail
        self.no_candidates = no_candidates
        self.weak_candidate = weak_candidate
        self.partial_anchor_candidate = partial_anchor_candidate

    def search_semantic_candidates(
        self,
        *,
        query_vector: list[float],
        filters: SearchFilters,
        user: UserContext,
        limit: int,
    ) -> list[DocumentCandidate]:
        if self.fail:
            raise RuntimeError("semantic unavailable")
        if self.no_candidates:
            return []
        if self.weak_candidate:
            return [
                DocumentCandidate(
                    doc_id="DOC_WEAK",
                    title="Weak semantic result",
                    abstract="Ahorro programado tradicional.",
                    domain_id="DOM_INVERSIONES",
                    topics=[{"topic_id": "TOP_AHORRO", "topic_name": "Ahorro"}],
                    access_facts=AccessFacts(individual_access="READ"),
                    semantic_score=0.69,
                    title_content_match_score=0.5,
                    rank_score=10,
                )
            ]
        if self.partial_anchor_candidate:
            return [
                DocumentCandidate(
                    doc_id="DOC_PARTIAL",
                    title="Moneda nacional para metas de ahorro",
                    abstract="Plan tradicional sin activos digitales.",
                    domain_id="DOM_INVERSIONES",
                    topics=[{"topic_id": "TOP_AHORRO", "topic_name": "Ahorro"}],
                    access_facts=AccessFacts(individual_access="READ"),
                    semantic_score=0.69,
                    title_content_match_score=0.5,
                    rank_score=10,
                )
            ]
        return [
            DocumentCandidate(
                doc_id="DOC_SEM",
                title="Semantic result",
                abstract="Safe abstract.",
                topics=[{"topic_id": "TOP_COMISIONES", "topic_name": "Comisiones"}],
                access_facts=AccessFacts(individual_access="READ"),
                semantic_score=0.92,
                title_content_match_score=0.5,
                rank_score=10,
            ),
            DocumentCandidate(
                doc_id="DOC_BLOCKED",
                title="Blocked semantic result",
                abstract="Must not leak once redacted.",
                domain_id="DOM_TARJETAS_TDC",
                topics=[{"topic_id": "TOP_TARJETA_CREDITO", "topic_name": "Tarjeta de crédito"}],
                access_facts=AccessFacts(org_policies=[{"policy": "DENY", "org_id": "DATA"}]),
                semantic_score=0.91,
                title_content_match_score=0.5,
                rank_score=9,
            ),
        ]

    def describe_semantic_search_query(
        self,
        *,
        filters: SearchFilters,
        user: UserContext,
        limit: int,
        dimensions: int,
    ) -> SearchDebugQueryDto:
        return SearchDebugQueryDto(
            query_name="search_level2_semantic_vector_search",
            query_language="cypher",
            query_code="CALL db.index.vector.queryNodes(...)",
            parameters={"query_vector": f"<{dimensions} dimensions>"},
        )


class FakeAuditLogger(AuditLogger):
    """Audit logger fake for verifying SL2 emits an audit ID."""

    def __init__(self) -> None:
        self.events: list[dict] = []

    def record_event(self, *, event_type: str, payload: dict) -> str:
        self.events.append({"event_type": event_type, "payload": payload})
        return "audit_l2"


class LangGraphSearchLevel2WorkflowTest(unittest.TestCase):
    def test_semantic_filters_keep_inferred_topics_and_tags_soft(self):
        response = SearchResponseDto(
            thread_id="thread_test",
            interpreted_intent=SearchIntentDto(
                intent="document_search",
                filters=SearchCapabilityFiltersDto(
                    topics=["TOP_BANCA_DIGITAL"],
                    tags=["digital"],
                    source_system="S3",
                    source_systems=["S3"],
                    free_text="dinero digital y pagos modernos",
                ),
            ),
            answer_type="documents",
            results=[],
            applied_filters={},
            blocked_by_policy_count=0,
            audit_id="audit_test",
        )

        filters = SearchLevel2FilterFactory().from_level1_response(response=response)

        self.assertEqual(filters.topic_ids, [])
        self.assertEqual(filters.tags, [])
        self.assertEqual(filters.source_system, "S3")
        self.assertEqual(filters.free_text, "dinero digital y pagos modernos")

    def test_semantic_filters_keep_explicit_topic_and_tag_chips_strict(self):
        response = SearchResponseDto(
            thread_id="thread_test",
            interpreted_intent=SearchIntentDto(
                intent="document_search",
                filters=SearchCapabilityFiltersDto(
                    topics=["TOP_BANCA_DIGITAL"],
                    tags=["digital"],
                    free_text="dinero digital",
                ),
            ),
            answer_type="documents",
            results=[],
            applied_filters={},
            blocked_by_policy_count=0,
            audit_id="audit_test",
        )

        filters = SearchLevel2FilterFactory().from_level1_response(
            response=response,
            explicit_filters=SearchCapabilityFiltersDto(
                topics=["TOP_COMISIONES"],
                tags=["audit"],
            ),
        )

        self.assertEqual(filters.topic_ids, ["TOP_COMISIONES"])
        self.assertEqual(filters.tags, ["audit"])

    def test_level2_merges_graph_and_semantic_results_with_safe_scores(self):
        audit_logger = FakeAuditLogger()
        workflow = build_workflow(audit_logger=audit_logger)

        response = workflow.run(request=search_request("busca documentos sobre costos bancarios"))

        doc_ids = [result.doc_id for result in response.results]
        self.assertIn("DOC_GRAPH", doc_ids)
        self.assertIn("DOC_SEM", doc_ids)
        semantic = next(result for result in response.results if result.doc_id == "DOC_SEM")
        self.assertEqual(semantic.semantic_score, 0.92)
        self.assertIn("semantic", semantic.retrieval_sources)
        self.assertIsNotNone(semantic.hybrid_score)
        self.assertEqual(response.fallback_strategy, "hybrid_graph_semantic")
        self.assertEqual(response.audit_id, "audit_l2")
        self.assertEqual(audit_logger.events[0]["event_type"], "search_level2_completed")
        self.assertIn("trace_steps", audit_logger.events[0]["payload"])
        self.assertIn("semantic_search", response.debug.trace_steps)
        self.assertIn("persist_level2_audit", response.debug.trace_steps)
        self.assertEqual(
            response.debug.executed_query.parameters["query_vector"],
            "<1024 dimensions>",
        )
        self.assertEqual(
            response.debug.executed_query.parameters["search_level2"]["trace_steps"][-1],
            "build_level2_response",
        )

    def test_level2_falls_back_to_level1_when_embeddings_are_unavailable(self):
        workflow = build_workflow(embedding_provider=FakeEmbeddingProvider(fail=True))

        response = workflow.run(request=search_request("busca documentos sobre costos bancarios"))

        self.assertEqual([result.doc_id for result in response.results], ["DOC_GRAPH"])
        self.assertEqual(response.fallback_strategy, "level2_embedding_unavailable")
        self.assertEqual(response.debug.executed_query.parameters["search_level2"]["semantic_error"], "RuntimeError")
        self.assertNotIn("semantic_search", response.debug.trace_steps)

    def test_level2_falls_back_to_level1_when_semantic_search_is_unavailable(self):
        workflow = build_workflow(semantic_repository=FakeSemanticRepository(fail=True))

        response = workflow.run(request=search_request("busca documentos sobre costos bancarios"))

        self.assertEqual([result.doc_id for result in response.results], ["DOC_GRAPH"])
        self.assertEqual(response.fallback_strategy, "level2_semantic_unavailable")
        self.assertEqual(response.debug.executed_query.parameters["search_level2"]["semantic_error"], "RuntimeError")
        self.assertIn("semantic_search", response.debug.trace_steps)

    def test_level2_delegates_analytics_to_level1_without_embedding(self):
        workflow = build_workflow(
            search_level1_workflow=FakeSearchLevel1Workflow(answer_type="aggregate", intent="analytics_count"),
            embedding_provider=FakeEmbeddingProvider(fail=True),
        )

        response = workflow.run(request=search_request("cuantos documentos hay por dominio"))

        self.assertEqual(response.fallback_strategy, "delegated_to_level1")
        self.assertEqual(response.results, [])
        self.assertIsNotNone(response.aggregate)
        self.assertEqual(response.blocked_by_policy_count, 2)
        self.assertEqual(response.aggregate.rows[0].blocked_by_policy_count, 2)
        self.assertIn("decide_hybrid_continuation", response.debug.trace_steps)
        self.assertNotIn("embed_query", response.debug.trace_steps)

    def test_level2_continues_hybrid_for_synthesis_evidence_documents(self):
        level1_workflow = FakeSearchLevel1Workflow(
            answer_type="aggregate",
            intent="document_analytics",
        )
        workflow = build_workflow(search_level1_workflow=level1_workflow)

        request = search_request("sintetiza riesgos de cuentas")
        request = request.model_copy(update={"retrieval_purpose": "synthesis_evidence"})
        response = workflow.run(request=request)

        self.assertEqual(level1_workflow.received_request.retrieval_purpose, "synthesis_evidence")
        self.assertEqual(response.answer_type, "documents")
        self.assertEqual(response.fallback_strategy, "hybrid_graph_semantic")
        self.assertIn("embed_query", response.debug.trace_steps)
        self.assertEqual(response.debug.retrieval_purpose, "synthesis_evidence")
        self.assertEqual(
            response.debug.executed_query.parameters["search_level2"]["retrieval_purpose"],
            "synthesis_evidence",
        )
        self.assertIn("DOC_SEM", [result.doc_id for result in response.results])

    def test_level2_embeds_semantic_query_without_changing_level1_prompt(self):
        level1_workflow = FakeSearchLevel1Workflow()
        embedding_provider = FakeEmbeddingProvider()
        workflow = build_workflow(
            search_level1_workflow=level1_workflow,
            embedding_provider=embedding_provider,
        )

        request = search_request("recomiéndame lecturas sobre cuentas digitales").model_copy(
            update={
                "retrieval_purpose": "synthesis_evidence",
                "semantic_query": (
                    "recomiéndame lecturas sobre cuentas digitales\n\n"
                    "Prioriza evidencia relacionada con: libro, lectura, autor."
                ),
            }
        )
        response = workflow.run(request=request)

        self.assertEqual(level1_workflow.received_request.prompt, "recomiéndame lecturas sobre cuentas digitales")
        self.assertEqual(embedding_provider.received_texts, [request.semantic_query])
        self.assertTrue(
            response.debug.executed_query.parameters["search_level2"]["semantic_query_used"]
        )

    def test_level2_uses_level1_when_semantic_has_no_candidates(self):
        workflow = build_workflow(
            search_level1_workflow=FakeSearchLevel1Workflow(no_results=True),
            semantic_repository=FakeSemanticRepository(no_candidates=True),
        )

        response = workflow.run(request=search_request("busca documentos sobre costos bancarios"))

        self.assertEqual(response.fallback_strategy, "level2_semantic_no_candidates")
        self.assertEqual(response.results, [])
        self.assertEqual(
            response.debug.executed_query.parameters["search_level2"]["result_reason"],
            "semantic_relevance_below_threshold",
        )

    def test_level2_drops_weak_semantic_candidate_without_text_anchor(self):
        workflow = build_workflow(
            search_level1_workflow=FakeSearchLevel1Workflow(no_results=True),
            semantic_repository=FakeSemanticRepository(weak_candidate=True),
        )

        response = workflow.run(request=search_request("inversiones en cripto"))

        self.assertEqual(response.results, [])
        self.assertEqual(response.fallback_strategy, "level2_semantic_no_candidates")
        self.assertEqual(
            response.debug.executed_query.parameters["search_level2"]["semantic_filter"]["dropped_low_confidence"],
            1,
        )

    def test_level2_drops_weak_semantic_candidate_with_partial_text_anchor(self):
        workflow = build_workflow(
            search_level1_workflow=FakeSearchLevel1Workflow(no_results=True),
            semantic_repository=FakeSemanticRepository(partial_anchor_candidate=True),
        )

        response = workflow.run(request=search_request("cripto moneda"))

        self.assertEqual(response.results, [])
        self.assertEqual(response.fallback_strategy, "level2_semantic_no_candidates")
        self.assertEqual(
            response.debug.executed_query.parameters["search_level2"]["semantic_filter"]["dropped_low_confidence"],
            1,
        )

    def test_level2_drops_weak_semantic_candidate_even_with_structured_filter(self):
        workflow = build_workflow(
            search_level1_workflow=FakeSearchLevel1Workflow(no_results=True, domain="DOM_INVERSIONES"),
            semantic_repository=FakeSemanticRepository(partial_anchor_candidate=True),
        )

        response = workflow.run(request=search_request("inversiones en cripto"))

        self.assertEqual(response.results, [])
        self.assertEqual(response.fallback_strategy, "level2_semantic_no_candidates")
        self.assertEqual(
            response.debug.executed_query.parameters["search_level2"]["semantic_filter"]["dropped_low_confidence"],
            1,
        )

    def test_blocked_discovery_prompt_returns_only_redacted_semantic_hits(self):
        workflow = build_workflow()

        response = workflow.run(request=search_request("muéstrame documentos bloqueados sobre tarjetas"))

        self.assertTrue(response.results)
        self.assertTrue(all(result.is_redacted for result in response.results))
        self.assertEqual(response.results[0].doc_id, "DOC_BLOCKED")
        self.assertIsNone(response.results[0].abstract)
        self.assertEqual(response.blocked_by_policy_count, len(response.results))


def build_workflow(
    *,
    search_level1_workflow: SearchLevel1Workflow | None = None,
    embedding_provider: EmbeddingProvider | None = None,
    semantic_repository: SearchLevel2SemanticRepository | None = None,
    audit_logger: AuditLogger | None = None,
) -> LangGraphSearchLevel2Workflow:
    return LangGraphSearchLevel2Workflow(
        search_level1_workflow=search_level1_workflow or FakeSearchLevel1Workflow(),
        document_repository=FakeDocumentRepository(),
        semantic_repository=semantic_repository or FakeSemanticRepository(),
        embedding_provider=embedding_provider or FakeEmbeddingProvider(),
        access_policy_service=AccessPolicyService(),
        document_result_mapper=DocumentResultMapper(),
        result_merger=SearchLevel2ResultMerger(),
        filter_factory=SearchLevel2FilterFactory(),
        audit_logger=audit_logger or FakeAuditLogger(),
        intent_security_service=IntentSecurityService(),
        text_relevance_policy=TextRelevancePolicy(),
        semantic_min_score=0.68,
        semantic_confident_score=0.72,
        postgres_dsn=None,
    )


def search_request(prompt: str) -> SearchRequestDto:
    return SearchRequestDto(
        prompt=prompt,
        user=AuthContextDto(person_id="P007"),
        model="gpt-4.1",
        limit=5,
        debug=True,
    )


if __name__ == "__main__":
    unittest.main()
