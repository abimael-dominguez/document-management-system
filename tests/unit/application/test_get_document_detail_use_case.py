"""Tests for protected document detail retrieval."""

from __future__ import annotations

import unittest

from src.application.dtos.auth_context_dto import AuthContextDto
from src.application.dtos.search_debug_dto import SearchDebugQueryDto
from src.application.interfaces.document_repository import DocumentRepository
from src.application.mappers.document_result_mapper import DocumentResultMapper
from src.application.use_cases.get_document_detail_use_case import GetDocumentDetailUseCase
from src.domain.entities.access_facts import AccessFacts
from src.domain.entities.document_candidate import DocumentCandidate
from src.domain.entities.search_filters import SearchFilters
from src.domain.entities.user_context import UserContext
from src.domain.services.access_policy_service import AccessPolicyService


class FakeDocumentRepository(DocumentRepository):
    def __init__(self, *, trusted_user: UserContext | None) -> None:
        self._trusted_user = trusted_user

    def search_candidates(
        self,
        *,
        filters: SearchFilters,
        user: UserContext,
        limit: int,
    ) -> list[DocumentCandidate]:
        return []

    def describe_search_query(
        self,
        *,
        filters: SearchFilters,
        user: UserContext,
        limit: int,
    ) -> SearchDebugQueryDto:
        return SearchDebugQueryDto(query_name="test", query_language="cypher", query_code="")

    def get_document(self, *, doc_id: str, user: UserContext) -> DocumentCandidate | None:
        return DocumentCandidate(
            doc_id=doc_id,
            title="Detalle autorizado",
            access_facts=AccessFacts(individual_access="READ"),
        )

    def get_user_context(self, *, person_id: str) -> UserContext | None:
        return self._trusted_user


class GetDocumentDetailUseCaseTest(unittest.TestCase):
    def test_unknown_user_raises_permission_error(self):
        use_case = GetDocumentDetailUseCase(
            document_repository=FakeDocumentRepository(trusted_user=None),
            access_policy_service=AccessPolicyService(),
            document_result_mapper=DocumentResultMapper(),
        )

        with self.assertRaises(PermissionError):
            use_case.run(doc_id="DOC001", user=AuthContextDto(person_id="P404"))


if __name__ == "__main__":
    unittest.main()
