"""Tests for Search Level 3 consultative synthesis use case."""

from __future__ import annotations

import unittest

from typing import get_args

from src.application.dtos.auth_context_dto import AuthContextDto
from src.application.dtos.document_result_dto import AccessDecisionDto, DocumentResultDto
from src.application.dtos.review_dto import (
    DocumentReviewsDto,
    ReviewSummaryDto,
    ReviewTopicDto,
)
from src.application.dtos.search_intent_dto import SearchIntentDto
from src.application.dtos.search_level3_dto import (
    SearchLevel3Mode,
    SearchLevel3RequestDto,
    SearchLevel3SynthesisPromptDto,
)
from src.application.dtos.search_request_dto import SearchRequestDto
from src.application.dtos.search_response_dto import SearchResponseDto
from src.application.interfaces.audit_logger import AuditLogger
from src.application.interfaces.document_reviews_reader import DocumentReviewsReader
from src.application.interfaces.search_level2_workflow import SearchLevel2Workflow
from src.application.interfaces.synthesis_provider import SynthesisProvider
from src.application.services.search_level2_evidence_packet_builder import (
    SearchLevel2EvidencePacketBuilder,
)
from src.application.services.search_level3_citation_validator import (
    SearchLevel3CitationValidator,
)
from src.application.services.search_level3_lens_evidence_policy import (
    SearchLevel3LensEvidencePolicy,
)
from src.application.services.search_level3_prompt_builder import SearchLevel3PromptBuilder
from src.application.services.search_level3_retrieval_planner import (
    SearchLevel3RetrievalPlanner,
)
from src.application.services.search_level3_review_insight_builder import (
    SearchLevel3ReviewInsightBuilder,
)
from src.application.services.search_level3_template_registry import (
    SynthesisTemplateRegistry,
)
from src.application.use_cases.run_search_level3_use_case import RunSearchLevel3UseCase


class FakeSearchLevel2Workflow(SearchLevel2Workflow):
    """Return a stable SL2 response and capture the request."""

    def __init__(self, *, response: SearchResponseDto) -> None:
        self.response = response
        self.received_request: SearchRequestDto | None = None

    def run(self, *, request: SearchRequestDto) -> SearchResponseDto:
        self.received_request = request
        return self.response


class RetryableEvidenceSearchLevel2Workflow(SearchLevel2Workflow):
    """Return blocked evidence first and visible evidence only on relaxed retry."""

    def __init__(self, *, blocked_doc: DocumentResultDto, visible_doc: DocumentResultDto) -> None:
        self.blocked_doc = blocked_doc
        self.visible_doc = visible_doc
        self.received_requests: list[SearchRequestDto] = []

    @property
    def received_request(self) -> SearchRequestDto | None:
        return self.received_requests[-1] if self.received_requests else None

    def run(self, *, request: SearchRequestDto) -> SearchResponseDto:
        self.received_requests.append(request)
        results = [self.visible_doc] if request.relax_inferred_filters else [self.blocked_doc]
        return SearchResponseDto(
            thread_id="thread_l2",
            interpreted_intent=SearchIntentDto(intent="document_search", free_text=request.prompt),
            answer_type="documents",
            results=results,
            applied_filters={"relaxed": request.relax_inferred_filters},
            fallback_strategy="relaxed_inferred_filters" if request.relax_inferred_filters else "hybrid_graph_semantic",
            blocked_by_policy_count=0 if request.relax_inferred_filters else 1,
            model_used=request.model or "gpt-4.1",
            audit_id="audit_l2",
        )


class StrictPromptSearchLevel2Workflow(SearchLevel2Workflow):
    """Fail when internal retrieval instructions leak into the user prompt."""

    _INTERNAL_FRAGMENTS = (
        "Busca documentos de referencia",
        "Enfoque discovery:",
        "Prioriza evidencia relacionada con:",
    )

    def __init__(self, *, visible_doc: DocumentResultDto) -> None:
        self.visible_doc = visible_doc
        self.received_requests: list[SearchRequestDto] = []

    @property
    def received_request(self) -> SearchRequestDto | None:
        return self.received_requests[-1] if self.received_requests else None

    def run(self, *, request: SearchRequestDto) -> SearchResponseDto:
        self.received_requests.append(request)
        leaked_internal_prompt = any(fragment in request.prompt for fragment in self._INTERNAL_FRAGMENTS)
        return SearchResponseDto(
            thread_id="thread_l2",
            interpreted_intent=SearchIntentDto(intent="document_search", free_text=request.prompt),
            answer_type="documents",
            results=[] if leaked_internal_prompt else [self.visible_doc],
            applied_filters={},
            fallback_strategy="hybrid_graph_semantic",
            blocked_by_policy_count=0,
            model_used=request.model or "gpt-4.1",
            audit_id="audit_l2",
        )


class FakeReviewsReader(DocumentReviewsReader):
    """Return one safe review summary per requested document."""

    def __init__(self) -> None:
        self.received_doc_ids: list[str] = []

    def run(
        self,
        *,
        doc_id: str,
        user: AuthContextDto,
        sort="most_helpful",
        query=None,
        topic_id=None,
        limit=20,
        cursor=None,
    ) -> DocumentReviewsDto | None:
        self.received_doc_ids.append(doc_id)
        return DocumentReviewsDto(
            doc_id=doc_id,
            avg_rating=4.3,
            review_count=2,
            summary=ReviewSummaryDto(
                summary_text=f"Usuarios consideran útil {doc_id}.",
                status="ready",
            ),
            topics=[
                ReviewTopicDto(
                    review_topic_id="RT1",
                    topic_name="Utilidad",
                    mention_count=2,
                )
            ],
        )


class FakeSynthesisProvider(SynthesisProvider):
    """Generate a cited answer and expose whether it was called."""

    def __init__(self, *, answer_markdown: str = "## Memo\n\nEvidencia [DOC_A].") -> None:
        self.answer_markdown = answer_markdown
        self.calls: list[SearchLevel3SynthesisPromptDto] = []

    def synthesize(self, *, request: SearchLevel3SynthesisPromptDto) -> str:
        self.calls.append(request)
        return self.answer_markdown


class InterruptedStreamSynthesisProvider(FakeSynthesisProvider):
    """Emit one chunk and then simulate a dropped upstream stream."""

    def stream_synthesize(self, *, request: SearchLevel3SynthesisPromptDto):
        self.calls.append(request)
        yield "## Memo parcial\n\nDocumento clave [DOC_A]."
        raise RuntimeError("incomplete chunked read")


class FakeAuditLogger(AuditLogger):
    """Capture audit payloads."""

    def __init__(self) -> None:
        self.events: list[dict] = []

    def record_event(self, *, event_type: str, payload: dict) -> str:
        self.events.append({"event_type": event_type, "payload": payload})
        return "audit_level3"


class SearchLevel3UseCaseTest(unittest.TestCase):
    """Verify SL3 orchestration, safety boundaries, and citations."""

    def test_runs_level2_before_synthesis_and_includes_reviews(self) -> None:
        provider = FakeSynthesisProvider(answer_markdown="## Memo\n\nDocumento clave [DOC_A].")
        reviews_reader = FakeReviewsReader()
        workflow = FakeSearchLevel2Workflow(response=self._level2_response([self._visible_doc("DOC_A")]))
        use_case = self._use_case(
            workflow=workflow,
            provider=provider,
            reviews_reader=reviews_reader,
        )

        response = use_case.run(request=self._request(prompt="haz un memo"))

        self.assertEqual(workflow.received_request.prompt, "haz un memo")
        self.assertIn("haz un memo", workflow.received_request.semantic_query)
        self.assertIn("Busca documentos de referencia", workflow.received_request.semantic_query)
        self.assertEqual(workflow.received_request.retrieval_purpose, "synthesis_evidence")
        self.assertEqual(len(provider.calls), 1)
        self.assertIn('"user_prompt": "haz un memo"', provider.calls[0].user_prompt)
        self.assertEqual(response.answer_type, "synthesis")
        self.assertEqual(response.citations[0].citation_id, "DOC_A")
        self.assertEqual(response.review_insights[0].summary_text, "Usuarios consideran útil DOC_A.")
        self.assertEqual(response.audit_id, "audit_level3")

    def test_stream_emits_status_delta_and_final_response(self) -> None:
        provider = FakeSynthesisProvider(answer_markdown="## Memo\n\nDocumento clave [DOC_A].")
        workflow = FakeSearchLevel2Workflow(response=self._level2_response([self._visible_doc("DOC_A")]))
        use_case = self._use_case(workflow=workflow, provider=provider)

        events = list(use_case.stream(request=self._request(prompt="haz un memo")))

        self.assertEqual(events[0]["event"], "status")
        self.assertEqual(events[1]["data"]["stage"], "evidence_ready")
        self.assertEqual(events[2]["event"], "status")
        self.assertEqual(events[3]["event"], "delta")
        self.assertIn("[DOC_A]", events[3]["data"]["text"])
        self.assertEqual(events[-1]["event"], "final")
        self.assertEqual(events[-1]["data"]["answer_type"], "synthesis")
        self.assertEqual(events[-1]["data"]["audit_id"], "audit_level3")

    def test_stream_returns_final_partial_response_when_provider_stream_breaks(self) -> None:
        provider = InterruptedStreamSynthesisProvider()
        workflow = FakeSearchLevel2Workflow(response=self._level2_response([self._visible_doc("DOC_A")]))
        use_case = self._use_case(workflow=workflow, provider=provider)

        events = list(use_case.stream(request=self._request(prompt="haz un memo", debug=True)))

        self.assertEqual([event["event"] for event in events], ["status", "status", "status", "delta", "status", "final"])
        self.assertEqual(events[-2]["data"]["stage"], "interrupted")
        final = events[-1]["data"]
        self.assertEqual(final["answer_type"], "synthesis")
        self.assertEqual(final["fallback_strategy"], "level3_stream_interrupted")
        self.assertIn("Memo parcial", final["answer_markdown"])
        self.assertIn("Síntesis interrumpida", final["answer_markdown"])
        self.assertEqual(final["debug"]["result_reason"], "level3_stream_interrupted")
        self.assertEqual(final["debug"]["stream_error_type"], "RuntimeError")
        self.assertEqual(final["debug"]["partial_chunk_count"], 1)

    def test_context_doc_ids_restrict_evidence_for_synthesis(self) -> None:
        provider = FakeSynthesisProvider(answer_markdown="## Memo\n\nDocumento seleccionado [DOC_B].")
        workflow = FakeSearchLevel2Workflow(
            response=self._level2_response([self._visible_doc("DOC_A"), self._visible_doc("DOC_B")])
        )
        use_case = self._use_case(workflow=workflow, provider=provider)

        response = use_case.run(
            request=self._request(
                prompt="sintetiza estos documentos",
                context_doc_ids=["DOC_B"],
            )
        )

        self.assertEqual([document.doc_id for document in response.evidence_documents], ["DOC_B"])
        self.assertIn('"doc_id": "DOC_B"', provider.calls[0].user_prompt)
        self.assertNotIn('"doc_id": "DOC_A"', provider.calls[0].user_prompt)

    def test_uses_architecture_template(self) -> None:
        provider = FakeSynthesisProvider(answer_markdown="## Arquitectura\n\nEvidencia [DOC_A].")
        workflow = FakeSearchLevel2Workflow(response=self._level2_response([self._visible_doc("DOC_A")]))
        use_case = self._use_case(workflow=workflow, provider=provider)

        response = use_case.run(
            request=self._request(
                prompt="diseña arquitectura",
                synthesis_mode="architecture_technology",
            )
        )

        self.assertEqual(response.synthesis_mode, "architecture_technology")
        self.assertEqual(response.template_version, "architecture_technology_v1")
        self.assertIn("Mapa de capacidades observadas", provider.calls[0].user_prompt)
        self.assertEqual(workflow.received_request.prompt, "diseña arquitectura")
        self.assertIn("canales digitales", workflow.received_request.semantic_query)
        self.assertIn("integracion", workflow.received_request.semantic_query)

    def test_uses_brief_discovery_template(self) -> None:
        provider = FakeSynthesisProvider(answer_markdown="### **Conecta cuentas y canales**\n\nEvidencia [DOC_A].")
        workflow = FakeSearchLevel2Workflow(response=self._level2_response([self._visible_doc("DOC_A")]))
        use_case = self._use_case(workflow=workflow, provider=provider)

        response = use_case.run(
            request=self._request(
                prompt="recomienda rutas entre cuentas digitales y canales",
                synthesis_mode="brief_discovery",
            )
        )

        self.assertEqual(response.synthesis_mode, "brief_discovery")
        self.assertEqual(response.template_version, "brief_discovery_v1")
        self.assertIn("B.R.I.E.F. Discovery", provider.calls[0].system_prompt)
        self.assertIn("exactamente 5 B.R.I.E.F.s", provider.calls[0].system_prompt)
        self.assertIn("Question (pregunta)", provider.calls[0].user_prompt)
        self.assertIn("Background (contexto)", provider.calls[0].user_prompt)
        self.assertIn("Relevance (relevancia)", provider.calls[0].user_prompt)
        self.assertIn("Follow-up (siguiente paso)", provider.calls[0].user_prompt)
        self.assertIn("Escribe explicaciones en español neutro", provider.calls[0].user_prompt)
        self.assertIn("Esto importa porque", provider.calls[0].system_prompt)
        self.assertNotIn("This matters to you because", provider.calls[0].system_prompt)
        self.assertIn("No agregues Nivel de confianza", provider.calls[0].user_prompt)
        self.assertIn("No copies metadata como inventario", provider.calls[0].user_prompt)
        self.assertNotIn("executive_conclusion", provider.calls[0].user_prompt)
        self.assertEqual(workflow.received_request.prompt, "recomienda rutas entre cuentas digitales y canales")
        self.assertIn("argumentos", workflow.received_request.semantic_query)
        self.assertIn("reviews", workflow.received_request.semantic_query)

    def test_accepts_legacy_graphrag_recommendation_alias(self) -> None:
        provider = FakeSynthesisProvider(answer_markdown="### **Argumento claro**\n\nEvidencia [DOC_A].")
        workflow = FakeSearchLevel2Workflow(response=self._level2_response([self._visible_doc("DOC_A")]))
        use_case = self._use_case(workflow=workflow, provider=provider)

        response = use_case.run(
            request=self._request(
                prompt="genera argumentos brief",
                synthesis_mode="graphrag_recommendation",
            )
        )

        self.assertEqual(response.synthesis_mode, "brief_discovery")
        self.assertEqual(response.template_version, "brief_discovery_v1")
        self.assertEqual(provider.calls[0].mode, "brief_discovery")

    def test_uses_document_recommender_template(self) -> None:
        provider = FakeSynthesisProvider(
            answer_markdown="Te recomiendo **Documento DOC_A**, un documento útil [DOC_A]."
        )
        workflow = FakeSearchLevel2Workflow(response=self._level2_response([self._visible_doc("DOC_A")]))
        use_case = self._use_case(workflow=workflow, provider=provider)

        response = use_case.run(
            request=self._request(
                prompt="recomiéndame documentos sobre cuentas digitales",
                synthesis_mode="document_recommender",
            )
        )

        self.assertEqual(response.synthesis_mode, "document_recommender")
        self.assertEqual(response.template_version, "document_recommender_v1")
        self.assertIn("Document Recommender", provider.calls[0].system_prompt)
        self.assertIn("máximo 3 documentos", provider.calls[0].system_prompt)
        self.assertIn("lens_context", provider.calls[0].user_prompt)
        self.assertIn("lens_priority", provider.calls[0].user_prompt)
        self.assertIn("qué aportan nuevo", provider.calls[0].user_prompt)
        self.assertNotIn("executive_conclusion", provider.calls[0].user_prompt)
        self.assertEqual(workflow.received_request.prompt, "recomiéndame documentos sobre cuentas digitales")
        self.assertIn("documentos complementarios", workflow.received_request.semantic_query)
        self.assertIn("contexto ampliado", workflow.received_request.semantic_query)

    def test_accepts_legacy_book_recommender_alias(self) -> None:
        provider = FakeSynthesisProvider(answer_markdown="Te recomiendo **Documento DOC_A** [DOC_A].")
        workflow = FakeSearchLevel2Workflow(response=self._level2_response([self._visible_doc("DOC_A")]))
        use_case = self._use_case(workflow=workflow, provider=provider)

        response = use_case.run(
            request=self._request(
                prompt="recomiéndame lecturas sobre cuentas digitales",
                synthesis_mode="book_recommender",
            )
        )

        self.assertEqual(response.synthesis_mode, "document_recommender")
        self.assertEqual(response.template_version, "document_recommender_v1")
        self.assertEqual(provider.calls[0].mode, "document_recommender")

    def test_lens_policy_does_not_filter_evidence_and_adds_annotations(self) -> None:
        provider = FakeSynthesisProvider(answer_markdown="## Memo\n\nVisible [DOC_A].")
        workflow = FakeSearchLevel2Workflow(
            response=self._level2_response([self._visible_doc("DOC_A"), self._redacted_doc("DOC_BLOCKED")])
        )
        use_case = self._use_case(workflow=workflow, provider=provider)

        response = use_case.run(
            request=self._request(
                prompt="recomiéndame documentos sobre cuentas digitales",
                synthesis_mode="document_recommender",
            )
        )

        self.assertEqual([document.doc_id for document in response.evidence_documents], ["DOC_A", "DOC_BLOCKED"])
        self.assertIn('"policy_version": "search_level3_lens_evidence_policy_v1"', provider.calls[0].user_prompt)
        self.assertIn('"doc_id": "DOC_A"', provider.calls[0].user_prompt)
        self.assertIn('"doc_id": "DOC_BLOCKED"', provider.calls[0].user_prompt)
        self.assertIn('"lens_signals"', provider.calls[0].user_prompt)
        self.assertNotIn("Protected text", provider.calls[0].user_prompt)

    def test_blocked_documents_do_not_contribute_content_or_review_text(self) -> None:
        provider = FakeSynthesisProvider(answer_markdown="## Memo\n\nVisible [DOC_A].")
        redacted = self._redacted_doc("DOC_BLOCKED")
        workflow = FakeSearchLevel2Workflow(response=self._level2_response([self._visible_doc("DOC_A"), redacted]))
        reviews_reader = FakeReviewsReader()
        use_case = self._use_case(
            workflow=workflow,
            provider=provider,
            reviews_reader=reviews_reader,
        )

        response = use_case.run(request=self._request(prompt="memo seguro"))

        self.assertEqual(response.blocked_evidence_count, 1)
        self.assertIn("DOC_BLOCKED", [citation.doc_id for citation in response.citations])
        self.assertNotIn("Protected text", provider.calls[0].user_prompt)
        self.assertNotIn("https://protected.test", provider.calls[0].user_prompt)
        self.assertEqual(reviews_reader.received_doc_ids, ["DOC_A"])

    def test_provider_is_not_called_without_visible_evidence(self) -> None:
        provider = FakeSynthesisProvider()
        workflow = FakeSearchLevel2Workflow(response=self._level2_response([self._redacted_doc("DOC_BLOCKED")]))
        use_case = self._use_case(workflow=workflow, provider=provider)

        response = use_case.run(request=self._request(prompt="memo sin acceso"))

        self.assertEqual(provider.calls, [])
        self.assertIn("Evidencia insuficiente", response.answer_markdown)
        self.assertIn("contenido no está disponible por permisos", response.answer_markdown)
        self.assertEqual(response.blocked_evidence_count, 1)

    def test_retries_with_relaxed_inferred_filters_when_first_evidence_is_only_blocked(self) -> None:
        provider = FakeSynthesisProvider(answer_markdown="## Arquitectura\n\nDocumento visible [DOC_A].")
        workflow = RetryableEvidenceSearchLevel2Workflow(
            blocked_doc=self._redacted_doc("DOC_BLOCKED"),
            visible_doc=self._visible_doc("DOC_A"),
        )
        use_case = self._use_case(workflow=workflow, provider=provider)

        response = use_case.run(
            request=self._request(
                prompt="Diseña arquitectura para contratación digital",
                synthesis_mode="architecture_technology",
                debug=True,
            )
        )

        self.assertEqual(len(workflow.received_requests), 2)
        self.assertFalse(workflow.received_requests[0].relax_inferred_filters)
        self.assertTrue(workflow.received_requests[1].relax_inferred_filters)
        self.assertEqual(response.answer_type, "synthesis")
        self.assertEqual(response.fallback_strategy, "relaxed_inferred_filters")
        self.assertEqual(response.debug["retrieval_retry"], "relaxed_inferred_filters")
        self.assertEqual([document.doc_id for document in response.evidence_documents], ["DOC_A"])
        self.assertEqual(len(provider.calls), 1)

    def test_does_not_retry_relaxed_evidence_when_context_documents_are_pinned(self) -> None:
        provider = FakeSynthesisProvider()
        workflow = RetryableEvidenceSearchLevel2Workflow(
            blocked_doc=self._redacted_doc("DOC_BLOCKED"),
            visible_doc=self._visible_doc("DOC_A"),
        )
        use_case = self._use_case(workflow=workflow, provider=provider)

        response = use_case.run(
            request=self._request(
                prompt="Sintetiza el documento seleccionado",
                context_doc_ids=["DOC_BLOCKED"],
                debug=True,
            )
        )

        self.assertEqual(len(workflow.received_requests), 1)
        self.assertFalse(workflow.received_requests[0].relax_inferred_filters)
        self.assertEqual(provider.calls, [])
        self.assertIn("Evidencia insuficiente", response.answer_markdown)
        self.assertIsNone(response.debug["retrieval_retry"])

    def test_overfetches_and_rebalances_visible_evidence_for_synthesis(self) -> None:
        provider = FakeSynthesisProvider(answer_markdown="## Memo\n\nEvidencia visible [DOC_VISIBLE_A].")
        workflow = FakeSearchLevel2Workflow(
            response=self._level2_response(
                [
                    self._redacted_doc("DOC_BLOCKED_A"),
                    self._redacted_doc("DOC_BLOCKED_B"),
                    self._redacted_doc("DOC_BLOCKED_C"),
                    self._visible_doc("DOC_VISIBLE_A"),
                    self._visible_doc("DOC_VISIBLE_B"),
                    self._visible_doc("DOC_VISIBLE_C"),
                ]
            )
        )
        use_case = self._use_case(workflow=workflow, provider=provider)

        response = use_case.run(
            request=self._request(
                prompt="Prepara una lectura financiera sobre costos y comisiones.",
                synthesis_mode="finance_executive",
                debug=True,
                limit=3,
            )
        )

        self.assertEqual(workflow.received_request.limit, 13)
        self.assertEqual(
            [document.doc_id for document in response.evidence_documents],
            ["DOC_VISIBLE_A", "DOC_VISIBLE_B", "DOC_BLOCKED_A"],
        )
        self.assertEqual(response.blocked_evidence_count, 1)
        self.assertEqual(len(provider.calls), 1)
        self.assertEqual(response.debug["visible_evidence_count"], 2)
        self.assertEqual(response.debug["blocked_evidence_count"], 1)

    def test_debug_reports_missing_generated_citations_and_retrieval_plan(self) -> None:
        provider = FakeSynthesisProvider(answer_markdown="## Memo\n\nCita inexistente [DOC_MISSING].")
        workflow = FakeSearchLevel2Workflow(response=self._level2_response([self._visible_doc("DOC_A")]))
        use_case = self._use_case(workflow=workflow, provider=provider)

        response = use_case.run(
            request=self._request(
                prompt="memo financiero",
                synthesis_mode="finance_executive",
                debug=True,
            )
        )

        self.assertEqual(response.debug["missing_citation_ids"], ["DOC_MISSING"])
        self.assertEqual(response.debug["retrieval_planner_version"], "search_level3_retrieval_planner_v1")
        self.assertIn("memo financiero", response.debug["retrieval_prompt"])
        self.assertIn("comisiones", response.debug["retrieval_mode_terms"])
        self.assertIn("GAT", response.debug["retrieval_mode_terms"])
        self.assertEqual(
            provider.calls[0].mode,
            "finance_executive",
        )
        self.assertIn('"user_prompt": "memo financiero"', provider.calls[0].user_prompt)
        self.assertIn(
            "retrieval_planner_version",
            self._last_audit_payload(use_case)["payload"],
        )

    def test_discovery_modes_keep_internal_retrieval_plan_out_of_prompt_across_users(self) -> None:
        cases = [
            ("po_discovery", "P007", "Propón mejoras de producto para cuentas digitales.", "experimento"),
            ("architecture_technology", "P007", "Diseña arquitectura para pagos digitales.", "integracion"),
            ("finance_executive", "P_ABIMAEL_DATA", "Prepara memo financiero de cuentas.", "comisiones"),
            ("sales_executive", "P007", "Prepara discovery comercial para canales WEB.", "objeciones"),
            ("cybersecurity", "P_ABIMAEL_DATA", "Evalúa riesgos de acceso y datos sensibles.", "sensibilidad"),
            ("brief_discovery", "P007", "Recomienda rutas entre cuentas, canales y costos.", "argumentos"),
            ("document_recommender", "P007", "Recomiéndame documentos sobre banca digital.", "documentos complementarios"),
        ]

        for mode, person_id, prompt, expected_semantic_term in cases:
            with self.subTest(mode=mode, person_id=person_id):
                provider = FakeSynthesisProvider(answer_markdown="## Síntesis\n\nEvidencia [DOC_A].")
                workflow = StrictPromptSearchLevel2Workflow(visible_doc=self._visible_doc("DOC_A"))
                use_case = self._use_case(workflow=workflow, provider=provider)

                response = use_case.run(
                    request=self._request(
                        prompt=prompt,
                        person_id=person_id,
                        synthesis_mode=mode,
                    )
                )

                self.assertEqual(response.answer_type, "synthesis")
                self.assertEqual(workflow.received_request.prompt, prompt)
                self.assertEqual(workflow.received_request.user.person_id, person_id)
                self.assertIn(expected_semantic_term, workflow.received_request.semantic_query)
                self.assertNotIn("Evidencia insuficiente", response.answer_markdown)
                self.assertEqual([document.doc_id for document in response.evidence_documents], ["DOC_A"])

    def _use_case(
        self,
        *,
        workflow: SearchLevel2Workflow,
        provider: FakeSynthesisProvider,
        reviews_reader: DocumentReviewsReader | None = None,
    ) -> RunSearchLevel3UseCase:
        return RunSearchLevel3UseCase(
            search_level2_workflow=workflow,
            evidence_packet_builder=SearchLevel2EvidencePacketBuilder(),
            template_registry=SynthesisTemplateRegistry(),
            retrieval_planner=SearchLevel3RetrievalPlanner(),
            review_insight_builder=SearchLevel3ReviewInsightBuilder(
                reviews_reader=reviews_reader or FakeReviewsReader(),
            ),
            lens_evidence_policy=SearchLevel3LensEvidencePolicy(),
            prompt_builder=SearchLevel3PromptBuilder(),
            citation_validator=SearchLevel3CitationValidator(),
            synthesis_provider=provider,
            audit_logger=FakeAuditLogger(),
            default_model="gpt-4.1",
        )

    def _last_audit_payload(self, use_case: RunSearchLevel3UseCase) -> dict:
        return use_case._audit_logger.events[-1]

    def _request(
        self,
        *,
        prompt: str,
        context_doc_ids: list[str] | None = None,
        synthesis_mode="po_discovery",
        person_id: str = "P007",
        debug: bool = False,
        limit: int = 10,
    ) -> SearchLevel3RequestDto:
        return SearchLevel3RequestDto(
            prompt=prompt,
            user=AuthContextDto(person_id=person_id),
            model="gpt-4.1",
            debug=debug,
            limit=limit,
            context_doc_ids=context_doc_ids or [],
            synthesis_mode=synthesis_mode,
        )

    def _level2_response(self, results: list[DocumentResultDto]) -> SearchResponseDto:
        return SearchResponseDto(
            thread_id="thread_l2",
            interpreted_intent=SearchIntentDto(intent="document_search", free_text="memo"),
            answer_type="documents",
            results=results,
            applied_filters={"domain": "test"},
            fallback_strategy="hybrid_graph_semantic",
            blocked_by_policy_count=len([result for result in results if result.is_redacted]),
            model_used="gpt-4.1",
            audit_id="audit_l2",
        )

    def _visible_doc(self, doc_id: str) -> DocumentResultDto:
        return DocumentResultDto(
            doc_id=doc_id,
            title=f"Documento {doc_id}",
            abstract=f"Resumen seguro de {doc_id}.",
            domain_name="Cuentas y TDD",
            collection_name="Collection: Demo",
            sensitivity_level="Internal",
            topics=[{"topic_id": "TOP_A", "topic_name": "Comisiones"}],
            semantic_score=0.8,
            hybrid_score=0.9,
            title_content_match_score=0.98,
            access=AccessDecisionDto(
                decision="ALLOWED_BY_DIRECT_ACCESS",
                reason="Allowed",
                access_level="READ",
            ),
        )

    def _redacted_doc(self, doc_id: str) -> DocumentResultDto:
        return DocumentResultDto(
            doc_id=doc_id,
            title=f"Documento {doc_id}",
            abstract="Protected text must not leak.",
            url="https://protected.test/doc",
            source_path="/secret/path",
            domain_name="Tarjetas TdC",
            sensitivity_level="Confidential",
            is_redacted=True,
            access=AccessDecisionDto(
                decision="DENIED_BY_ORG_POLICY",
                reason="Blocked",
            ),
        )


class SearchLevel3RetrievalPlannerTest(unittest.TestCase):
    """Verify mode-specific SL3 retrieval prompt expansion."""

    def test_every_declared_mode_has_template_and_retrieval_plan(self) -> None:
        modes = get_args(SearchLevel3Mode)
        registry = SynthesisTemplateRegistry()
        planner = SearchLevel3RetrievalPlanner()

        for mode in modes:
            with self.subTest(mode=mode):
                template = registry.get(mode=mode)
                plan = planner.build(prompt="Analiza cuentas digitales", mode=mode)

                self.assertEqual(template.mode, mode)
                self.assertTrue(template.version)
                self.assertTrue(template.system_prompt)
                self.assertEqual(plan.mode, mode)
                self.assertTrue(plan.mode_terms)
                self.assertIn("Analiza cuentas digitales", plan.retrieval_prompt)

    def test_expands_each_discovery_mode_with_auditable_terms(self) -> None:
        planner = SearchLevel3RetrievalPlanner()
        expectations = {
            "po_discovery": ["experimento", "beneficios"],
            "architecture_technology": ["canales digitales", "integracion"],
            "finance_executive": ["comisiones", "GAT"],
            "sales_executive": ["segmentos", "objeciones"],
            "cybersecurity": ["sensibilidad", "permisos"],
            "brief_discovery": ["argumentos", "reviews"],
            "document_recommender": ["documentos complementarios", "contexto ampliado"],
        }

        for mode, expected_terms in expectations.items():
            with self.subTest(mode=mode):
                plan = planner.build(prompt="Analiza cuentas digitales", mode=mode)

                self.assertEqual(plan.original_prompt, "Analiza cuentas digitales")
                self.assertEqual(plan.mode, mode)
                self.assertEqual(plan.planner_version, "search_level3_retrieval_planner_v1")
                self.assertIn("Analiza cuentas digitales", plan.retrieval_prompt)
                self.assertIn("Busca documentos de referencia", plan.retrieval_prompt)
                for term in expected_terms:
                    self.assertIn(term, plan.mode_terms)
                    self.assertIn(term, plan.retrieval_prompt)

    def test_does_not_invent_document_ids_or_permissions(self) -> None:
        planner = SearchLevel3RetrievalPlanner()

        plan = planner.build(prompt="Haz discovery comercial", mode="sales_executive")

        self.assertNotIn("DOC", plan.retrieval_prompt)
        self.assertNotIn("permiso concedido", plan.retrieval_prompt.lower())
        self.assertNotIn("allowed", plan.retrieval_prompt.lower())


if __name__ == "__main__":
    unittest.main()
