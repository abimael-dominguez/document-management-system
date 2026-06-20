"""Tests for graph recommendation use case."""

from __future__ import annotations

import unittest

from src.application.dtos.auth_context_dto import AuthContextDto
from src.application.dtos.graph_recommendation_dto import GraphRecommendationRequestDto
from src.application.dtos.search_debug_dto import SearchDebugQueryDto
from src.application.interfaces.document_repository import DocumentRepository
from src.application.interfaces.graph_recommendation_repository import GraphRecommendationRepository
from src.application.mappers.document_result_mapper import DocumentResultMapper
from src.application.use_cases.get_graph_recommendations_use_case import GetGraphRecommendationsUseCase
from src.domain.entities.access_facts import AccessFacts
from src.domain.entities.document_candidate import DocumentCandidate
from src.domain.entities.graph_recommendation_candidate import GraphRecommendationCandidate
from src.domain.entities.search_filters import SearchFilters
from src.domain.entities.topic_ref import TopicRef
from src.domain.entities.user_context import UserContext
from src.domain.services.access_policy_service import AccessPolicyService


class FakeDocumentRepository(DocumentRepository):
    def __init__(self, *, unknown_user: bool = False, blocked_doc_ids: set[str] | None = None) -> None:
        self.unknown_user = unknown_user
        self.blocked_doc_ids = blocked_doc_ids or set()

    def search_candidates(self, *, filters: SearchFilters, user: UserContext, limit: int):
        return []

    def describe_search_query(self, *, filters: SearchFilters, user: UserContext, limit: int):
        return SearchDebugQueryDto(query_name="test", query_language="cypher", query_code="")

    def get_document(self, *, doc_id: str, user: UserContext):
        return DocumentCandidate(
            doc_id=doc_id,
            title=doc_id,
            access_facts=AccessFacts() if doc_id in self.blocked_doc_ids else AccessFacts(individual_access="READ"),
        )

    def get_user_context(self, *, person_id: str) -> UserContext | None:
        if self.unknown_user:
            return None
        return UserContext(person_id=person_id)


class FakeGraphRecommendationRepository(GraphRecommendationRepository):
    def __init__(self) -> None:
        self.calls = 0
        self.received_seed_doc_ids: list[str] = []
        self.received_excluded_doc_ids: list[str] = []

    def list_graph_recommendation_candidates(
        self,
        *,
        seed_doc_ids: list[str],
        excluded_doc_ids: list[str],
        user: UserContext,
        limit: int,
    ):
        self.calls += 1
        self.received_seed_doc_ids = seed_doc_ids
        self.received_excluded_doc_ids = excluded_doc_ids
        return [
            GraphRecommendationCandidate(
                document=DocumentCandidate(
                    doc_id="DOC001",
                    title="Documento ya visible",
                    access_facts=AccessFacts(individual_access="READ"),
                ),
                shared_topic_count=3,
                jaccard_score=0.8,
                cosine_score=0.9,
                recommender_score=0.845,
            ),
            GraphRecommendationCandidate(
                document=DocumentCandidate(
                    doc_id="DOC_REC",
                    title="Documento recomendado",
                    access_facts=AccessFacts(individual_access="READ"),
                ),
                shared_topic_count=2,
                jaccard_score=0.5,
                cosine_score=0.7,
                recommender_score=0.6,
                recommendation_type="Contexto ampliado",
                shared_topics=[TopicRef(topic_id="TOP_A", topic_name="A")],
                differentiator_topics=[TopicRef(topic_id="TOP_B", topic_name="B")],
            ),
            GraphRecommendationCandidate(
                document=DocumentCandidate(
                    doc_id="DOC_BLOCKED",
                    title="Documento bloqueado",
                    access_facts=AccessFacts(),
                ),
                shared_topic_count=1,
            ),
        ]

    def describe_graph_recommendation_query(
        self,
        *,
        seed_doc_ids: list[str],
        excluded_doc_ids: list[str],
        user: UserContext,
        limit: int,
    ):
        return SearchDebugQueryDto(
            query_name="search_level1_graph_recommendations",
            query_language="cypher",
            query_code="MATCH (d)",
            parameters={"seed_doc_ids": seed_doc_ids, "excluded_doc_ids": excluded_doc_ids, "limit": limit},
        )


class GraphRecommendationsUseCaseTest(unittest.TestCase):
    def test_empty_seeds_return_empty_response_without_querying_graph(self):
        graph_repository = FakeGraphRecommendationRepository()
        use_case = self._use_case(graph_repository=graph_repository, debug_responses_enabled=True)

        response = use_case.run(
            request=GraphRecommendationRequestDto(seed_doc_ids=[], excluded_doc_ids=[], debug=True),
            user=AuthContextDto(person_id="P007"),
        )

        self.assertEqual(response.recommendations, [])
        self.assertEqual(graph_repository.calls, 0)
        self.assertIsNotNone(response.debug)

    def test_hides_debug_when_debug_responses_are_disabled(self):
        use_case = self._use_case(debug_responses_enabled=False)

        response = use_case.run(
            request=GraphRecommendationRequestDto(seed_doc_ids=[], excluded_doc_ids=[], debug=True),
            user=AuthContextDto(person_id="P007"),
        )

        self.assertIsNone(response.debug)

    def test_filters_blocked_candidates_and_maps_recommendation(self):
        graph_repository = FakeGraphRecommendationRepository()
        use_case = self._use_case(graph_repository=graph_repository)

        response = use_case.run(
            request=GraphRecommendationRequestDto(
                seed_doc_ids=["DOC001", "DOC001", "DOC002", "DOC003"],
                excluded_doc_ids=["DOC001", "DOC002"],
                limit=10,
            ),
            user=AuthContextDto(person_id="P007"),
        )

        self.assertEqual(graph_repository.received_seed_doc_ids, ["DOC001", "DOC002", "DOC003"])
        self.assertEqual(graph_repository.received_excluded_doc_ids, ["DOC001", "DOC002"])
        self.assertEqual(len(response.recommendations), 1)
        self.assertEqual(response.recommendations[0].document.doc_id, "DOC_REC")
        self.assertEqual(response.recommendations[0].recommendation_type, "Contexto ampliado")
        self.assertEqual(response.recommendations[0].jaccard_score, 0.5)
        self.assertEqual(response.recommendations[0].cosine_score, 0.7)
        self.assertEqual(response.recommendations[0].recommender_score, 0.6)
        self.assertEqual(response.blocked_by_policy_count, 1)

    def test_uses_only_authorized_seed_documents(self):
        document_repository = FakeDocumentRepository(blocked_doc_ids={"DOC_BLOCKED"})
        graph_repository = FakeGraphRecommendationRepository()
        use_case = self._use_case(
            document_repository=document_repository,
            graph_repository=graph_repository,
        )

        response = use_case.run(
            request=GraphRecommendationRequestDto(
                seed_doc_ids=["DOC_BLOCKED", "DOC001", "DOC002"],
                excluded_doc_ids=["DOC_BLOCKED", "DOC001"],
                limit=10,
            ),
            user=AuthContextDto(person_id="P007"),
        )

        self.assertEqual(graph_repository.received_seed_doc_ids, ["DOC001", "DOC002"])
        self.assertEqual(response.recommendations[0].document.doc_id, "DOC_REC")

    def test_unknown_user_is_rejected(self):
        use_case = self._use_case(document_repository=FakeDocumentRepository(unknown_user=True))

        with self.assertRaises(PermissionError):
            use_case.run(
                request=GraphRecommendationRequestDto(seed_doc_ids=["DOC001"]),
                user=AuthContextDto(person_id="P404"),
            )

    def _use_case(
        self,
        *,
        document_repository: FakeDocumentRepository | None = None,
        graph_repository: FakeGraphRecommendationRepository | None = None,
        debug_responses_enabled: bool = False,
    ) -> GetGraphRecommendationsUseCase:
        return GetGraphRecommendationsUseCase(
            document_repository=document_repository or FakeDocumentRepository(),
            graph_recommendation_repository=graph_repository or FakeGraphRecommendationRepository(),
            access_policy_service=AccessPolicyService(),
            document_result_mapper=DocumentResultMapper(),
            debug_responses_enabled=debug_responses_enabled,
        )


if __name__ == "__main__":
    unittest.main()
