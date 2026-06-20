"""Integration-style test for the Search Level 1 workflow with fake adapters."""

from __future__ import annotations

import unittest

from src.application.dtos.auth_context_dto import AuthContextDto
from src.application.dtos.catalog_context_dto import CatalogContextDto, DomainCatalogItemDto, TopicCatalogItemDto
from src.application.dtos.search_debug_dto import SearchDebugQueryDto
from src.application.dtos.search_intent_dto import SearchIntentDto
from src.application.dtos.search_request_dto import SearchRequestDto
from src.application.interfaces.audit_logger import AuditLogger
from src.application.interfaces.catalog_provider import CatalogProvider
from src.application.interfaces.document_repository import DocumentRepository
from src.application.interfaces.intent_parser import IntentParser
from src.application.mappers.document_result_mapper import DocumentResultMapper
from src.application.services.search_level1_aggregate_builder import SearchLevel1AggregateBuilder
from src.application.services.search_level1_intent_normalizer import SearchLevel1IntentNormalizer
from src.application.use_cases.run_search_level1_use_case import RunSearchLevel1UseCase
from src.domain.entities.access_facts import AccessFacts
from src.domain.entities.document_candidate import DocumentCandidate
from src.domain.entities.search_filters import SearchFilters
from src.domain.entities.user_context import UserContext
from src.domain.services.access_policy_service import AccessPolicyService
from src.domain.services.document_ranker import DocumentRanker
from src.domain.services.intent_security_service import IntentSecurityService
from src.domain.services.text_relevance_policy import TextRelevancePolicy
from src.infrastructure.adapters.langgraph_search_level1_workflow import LangGraphSearchLevel1Workflow


class FakeCatalogProvider(CatalogProvider):
    def get_search_context(self) -> CatalogContextDto:
        return CatalogContextDto(
            topics=[
                TopicCatalogItemDto(
                    topic_id="TOP_CUENTA_DEPOSITO",
                    topic_name="Cuenta de depósito",
                    topic_slug="cuenta_de_deposito",
                )
            ],
            domains=[DomainCatalogItemDto(domain_id="DOM_CUENTAS_TDD", domain_name="Cuentas y TDD")],
            sensitivity_levels=["Public", "Internal"],
        )


class FakeIntentParser(IntentParser):
    def __init__(self) -> None:
        self.seen_model: str | None = None

    def parse(self, *, prompt: str, catalog: CatalogContextDto, model: str) -> SearchIntentDto:
        self.seen_model = model
        return SearchIntentDto(
            intent="document_search",
            topics=["TOP_CUENTA_DEPOSITO"],
            domain="DOM_CUENTAS_TDD",
            free_text=prompt,
            confidence=0.9,
        )


class EmptyCollectionIntentParser(IntentParser):
    def parse(self, *, prompt: str, catalog: CatalogContextDto, model: str) -> SearchIntentDto:
        return SearchIntentDto(
            intent="document_search",
            topics=["TOP_CUENTA_DEPOSITO", ""],
            domain="DOM_CUENTAS_TDD",
            collection="",
            sensitivity_level="Internal",
            free_text="",
            confidence=0.8,
        )


class FakeDocumentRepository(DocumentRepository):
    def __init__(self) -> None:
        self.seen_filters = []

    def get_user_context(self, *, person_id: str) -> UserContext | None:
        return UserContext(person_id=person_id, organization_unit="CORPORATE SECURITY")

    def search_candidates(
        self,
        *,
        filters: SearchFilters,
        user: UserContext,
        limit: int,
    ) -> list[DocumentCandidate]:
        self.seen_filters.append(filters)
        return [
            DocumentCandidate(
                doc_id="DOC001",
                title="Cuenta de depósito permitida por override",
                domain_id="DOM_CUENTAS_TDD",
                title_content_match_score=0.98,
                topics=[{"topic_id": "TOP_CUENTA_DEPOSITO"}],
                access_facts=AccessFacts(
                    individual_access="READ",
                    org_policies=[{"policy": "DENY", "org_id": "CORPORATE SECURITY"}],
                    overrides=[
                        {
                            "override_id": "OVR001",
                            "access_level": "READ",
                            "reason": "Security investigation",
                            "approved_by": "P_CISO",
                            "valid_from": "2026-05-16T00:00:00+00:00",
                            "valid_until": "2026-12-31T23:59:59+00:00",
                            "active": True,
                        }
                    ],
                ),
            ),
            DocumentCandidate(
                doc_id="DOC002",
                title="Cuenta de depósito bloqueada por DENY",
                domain_id="DOM_CUENTAS_TDD",
                title_content_match_score=0.99,
                topics=[{"topic_id": "TOP_CUENTA_DEPOSITO"}],
                access_facts=AccessFacts(
                    individual_access="READ",
                    org_policies=[{"policy": "DENY", "org_id": "CORPORATE SECURITY"}],
                ),
            ),
        ]

    def describe_search_query(
        self,
        *,
        filters: SearchFilters,
        user: UserContext,
        limit: int,
    ) -> SearchDebugQueryDto:
        return SearchDebugQueryDto(
            query_name="fake_search_level1_document_search",
            query_language="cypher",
            query_code="MATCH (d:Document) RETURN d LIMIT $limit",
            parameters={
                "topic_ids": filters.topic_ids,
                "domain_id": filters.domain_id,
                "person_id": user.person_id,
                "limit": limit,
            },
        )

    def get_document(self, *, doc_id: str, user: UserContext) -> DocumentCandidate | None:
        return None


class EmptyThenInternalDocumentRepository(FakeDocumentRepository):
    def search_candidates(
        self,
        *,
        filters: SearchFilters,
        user: UserContext,
        limit: int,
    ) -> list[DocumentCandidate]:
        self.seen_filters.append(filters)
        if filters.domain_id:
            return []
        return [
            DocumentCandidate(
                doc_id="DOC007",
                title="Documento interno",
                domain_id="DOM_CUENTAS_TDD",
                sensitivity_level="Internal",
                title_content_match_score=0.99,
                topics=[{"topic_id": "TOP_CUENTA_DEPOSITO"}],
                access_facts=AccessFacts(individual_access="READ"),
            )
        ]


class FakeAuditLogger(AuditLogger):
    def __init__(self) -> None:
        self.payloads = []

    def record_event(self, *, event_type: str, payload: dict) -> str:
        self.payloads.append((event_type, payload))
        return "audit_1"


def build_workflow(
    *,
    catalog_provider: CatalogProvider,
    intent_parser: IntentParser,
    document_repository: DocumentRepository,
    audit_logger: AuditLogger,
    access_policy_service: AccessPolicyService,
    document_ranker: DocumentRanker,
    intent_security_service: IntentSecurityService,
    default_model: str,
    allowed_models: list[str],
    debug_responses_enabled: bool = False,
) -> LangGraphSearchLevel1Workflow:
    use_case = RunSearchLevel1UseCase(
        catalog_provider=catalog_provider,
        intent_parser=intent_parser,
        document_repository=document_repository,
        audit_logger=audit_logger,
        access_policy_service=access_policy_service,
        document_ranker=document_ranker,
        intent_security_service=intent_security_service,
        document_result_mapper=DocumentResultMapper(),
        intent_normalizer=SearchLevel1IntentNormalizer(),
        text_relevance_policy=TextRelevancePolicy(),
        aggregate_builder=SearchLevel1AggregateBuilder(),
        default_model=default_model,
        allowed_models=allowed_models,
        debug_responses_enabled=debug_responses_enabled,
    )
    return LangGraphSearchLevel1Workflow(use_case=use_case)


class SearchLevel1WorkflowTest(unittest.TestCase):
    def test_filters_denied_documents_after_retrieval(self):
        audit_logger = FakeAuditLogger()
        document_repository = FakeDocumentRepository()
        intent_parser = FakeIntentParser()
        workflow = build_workflow(
            catalog_provider=FakeCatalogProvider(),
            intent_parser=intent_parser,
            document_repository=document_repository,
            audit_logger=audit_logger,
            access_policy_service=AccessPolicyService(),
            document_ranker=DocumentRanker(),
            intent_security_service=IntentSecurityService(),
            default_model="gpt-4o-mini",
            allowed_models=["gpt-4o-mini", "gpt-4o"],
        )

        response = workflow.run(
            request=SearchRequestDto(
                prompt="Busca cuentas de depósito",
                model="gpt-4o",
                user=AuthContextDto(person_id="P007"),
            )
        )

        self.assertEqual([result.doc_id for result in response.results], ["DOC002", "DOC001"])
        self.assertTrue(response.results[0].is_redacted)
        self.assertEqual(response.results[0].access.decision, "BLOCKED")
        self.assertIsNone(response.results[0].abstract)
        self.assertEqual(response.blocked_by_policy_count, 1)
        self.assertEqual(response.audit_id, "audit_1")
        self.assertEqual(response.model_used, "gpt-4o")
        self.assertEqual(intent_parser.seen_model, "gpt-4o")
        self.assertEqual(audit_logger.payloads[0][0], "search_level1_completed")
        self.assertEqual(document_repository.seen_filters[0].free_text, "Busca cuentas de depósito")
        self.assertIn("query_debug", audit_logger.payloads[0][1])

    def test_returns_debug_block_when_requested_and_enabled(self):
        workflow = build_workflow(
            catalog_provider=FakeCatalogProvider(),
            intent_parser=FakeIntentParser(),
            document_repository=FakeDocumentRepository(),
            audit_logger=FakeAuditLogger(),
            access_policy_service=AccessPolicyService(),
            document_ranker=DocumentRanker(),
            intent_security_service=IntentSecurityService(),
            default_model="gpt-4o-mini",
            allowed_models=["gpt-4o-mini"],
            debug_responses_enabled=True,
        )

        response = workflow.run(
            request=SearchRequestDto(
                prompt="Busca cuentas de depósito",
                debug=True,
                user=AuthContextDto(person_id="P007"),
            )
        )

        self.assertIsNotNone(response.debug)
        self.assertEqual(response.debug.prompt, "Busca cuentas de depósito")
        self.assertEqual(response.debug.executed_query.query_name, "fake_search_level1_document_search")
        self.assertEqual(response.debug.executed_query.parameters["person_id"], "P007")

    def test_hides_debug_block_when_env_flag_is_disabled(self):
        workflow = build_workflow(
            catalog_provider=FakeCatalogProvider(),
            intent_parser=FakeIntentParser(),
            document_repository=FakeDocumentRepository(),
            audit_logger=FakeAuditLogger(),
            access_policy_service=AccessPolicyService(),
            document_ranker=DocumentRanker(),
            intent_security_service=IntentSecurityService(),
            default_model="gpt-4o-mini",
            allowed_models=["gpt-4o-mini"],
            debug_responses_enabled=False,
        )

        response = workflow.run(
            request=SearchRequestDto(
                prompt="Busca cuentas de depósito",
                debug=True,
                user=AuthContextDto(person_id="P007"),
            )
        )

        self.assertIsNone(response.debug)

    def test_hides_debug_block_when_request_does_not_ask_for_it(self):
        workflow = build_workflow(
            catalog_provider=FakeCatalogProvider(),
            intent_parser=FakeIntentParser(),
            document_repository=FakeDocumentRepository(),
            audit_logger=FakeAuditLogger(),
            access_policy_service=AccessPolicyService(),
            document_ranker=DocumentRanker(),
            intent_security_service=IntentSecurityService(),
            default_model="gpt-4o-mini",
            allowed_models=["gpt-4o-mini"],
            debug_responses_enabled=True,
        )

        response = workflow.run(
            request=SearchRequestDto(
                prompt="Busca cuentas de depósito",
                debug=False,
                user=AuthContextDto(person_id="P007"),
            )
        )

        self.assertIsNone(response.debug)

    def test_normalizes_empty_intent_values_before_querying(self):
        document_repository = FakeDocumentRepository()
        workflow = build_workflow(
            catalog_provider=FakeCatalogProvider(),
            intent_parser=EmptyCollectionIntentParser(),
            document_repository=document_repository,
            audit_logger=FakeAuditLogger(),
            access_policy_service=AccessPolicyService(),
            document_ranker=DocumentRanker(),
            intent_security_service=IntentSecurityService(),
            default_model="gpt-4o-mini",
            allowed_models=["gpt-4o-mini"],
        )

        response = workflow.run(
            request=SearchRequestDto(
                prompt="Busca documentos internos del dominio Cuentas y TDD",
                user=AuthContextDto(person_id="P007"),
            )
        )

        self.assertEqual(response.interpreted_intent.collection, None)
        self.assertEqual(response.interpreted_intent.free_text, None)
        self.assertEqual(response.interpreted_intent.topics, ["TOP_CUENTA_DEPOSITO"])
        self.assertIsNone(document_repository.seen_filters[0].collection_id)

    def test_synthesis_evidence_relaxes_free_text_when_catalog_filters_exist(self):
        document_repository = FakeDocumentRepository()
        workflow = build_workflow(
            catalog_provider=FakeCatalogProvider(),
            intent_parser=FakeIntentParser(),
            document_repository=document_repository,
            audit_logger=FakeAuditLogger(),
            access_policy_service=AccessPolicyService(),
            document_ranker=DocumentRanker(),
            intent_security_service=IntentSecurityService(),
            default_model="gpt-4o-mini",
            allowed_models=["gpt-4o-mini"],
        )

        response = workflow.run(
            request=SearchRequestDto(
                prompt="Diseña una arquitectura candidata para contratación digital usando evidencia documental",
                retrieval_purpose="synthesis_evidence",
                user=AuthContextDto(person_id="P007"),
            )
        )

        self.assertEqual(response.answer_type, "documents")
        self.assertEqual(response.interpreted_intent.topics, ["TOP_CUENTA_DEPOSITO"])
        self.assertIsNone(response.interpreted_intent.free_text)
        self.assertIsNone(document_repository.seen_filters[0].free_text)

    def test_fallback_preserves_sensitivity_filter(self):
        document_repository = EmptyThenInternalDocumentRepository()
        workflow = build_workflow(
            catalog_provider=FakeCatalogProvider(),
            intent_parser=EmptyCollectionIntentParser(),
            document_repository=document_repository,
            audit_logger=FakeAuditLogger(),
            access_policy_service=AccessPolicyService(),
            document_ranker=DocumentRanker(),
            intent_security_service=IntentSecurityService(),
            default_model="gpt-4o-mini",
            allowed_models=["gpt-4o-mini"],
        )

        response = workflow.run(
            request=SearchRequestDto(
                prompt="Busca documentos internos del dominio Cuentas y TDD",
                user=AuthContextDto(person_id="P007"),
            )
        )

        self.assertEqual(response.fallback_strategy, "relaxed_relevance_filters")
        self.assertEqual(document_repository.seen_filters[1].sensitivity_level, "Internal")
        self.assertIsNone(document_repository.seen_filters[1].domain_id)
        self.assertEqual([result.doc_id for result in response.results], ["DOC007"])

    def test_rejects_model_outside_allowlist(self):
        workflow = build_workflow(
            catalog_provider=FakeCatalogProvider(),
            intent_parser=FakeIntentParser(),
            document_repository=FakeDocumentRepository(),
            audit_logger=FakeAuditLogger(),
            access_policy_service=AccessPolicyService(),
            document_ranker=DocumentRanker(),
            intent_security_service=IntentSecurityService(),
            default_model="gpt-4o-mini",
            allowed_models=["gpt-4o-mini"],
        )

        with self.assertRaises(ValueError):
            workflow.run(
                request=SearchRequestDto(
                    prompt="Busca cuentas de depósito",
                    model="not-a-real-allowed-model",
                    user=AuthContextDto(person_id="P007"),
                )
            )


if __name__ == "__main__":
    unittest.main()
