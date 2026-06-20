"""Tests for audited temporary document access requests."""

from __future__ import annotations

import unittest

from src.application.dtos.access_request_dto import CreateAccessRequestDto
from src.application.dtos.auth_context_dto import AuthContextDto
from src.application.interfaces.access_request_repository import AccessRequestRepository
from src.application.interfaces.audit_logger import AuditLogger
from src.application.interfaces.document_repository import DocumentRepository
from src.application.use_cases.request_document_access_use_case import RequestDocumentAccessUseCase
from src.domain.entities.access_facts import AccessFacts
from src.domain.entities.access_request import AccessRequest
from src.domain.entities.document_candidate import DocumentCandidate
from src.domain.entities.search_filters import SearchFilters
from src.domain.entities.user_context import UserContext
from src.domain.services.access_policy_service import AccessPolicyService


class FakeDocumentRepository(DocumentRepository):
    def __init__(self, *, unknown_user: bool = False, already_allowed: bool = False, missing_document: bool = False) -> None:
        self.unknown_user = unknown_user
        self.already_allowed = already_allowed
        self.missing_document = missing_document

    def search_candidates(self, *, filters: SearchFilters, user: UserContext, limit: int):
        return []

    def describe_search_query(self, *, filters: SearchFilters, user: UserContext, limit: int):
        raise NotImplementedError

    def get_document(self, *, doc_id: str, user: UserContext) -> DocumentCandidate | None:
        if self.missing_document:
            return None
        return DocumentCandidate(
            doc_id=doc_id,
            title="Documento protegido",
            access_facts=AccessFacts(individual_access="READ") if self.already_allowed else AccessFacts(),
        )

    def get_user_context(self, *, person_id: str) -> UserContext | None:
        if self.unknown_user:
            return None
        return UserContext(person_id=person_id, organization_area="DATA")


class FakeAccessRequestRepository(AccessRequestRepository):
    def __init__(self) -> None:
        self.saved_request = None

    def create_approved_access_request(self, *, request):
        self.saved_request = request
        return request


class FakeAuditLogger(AuditLogger):
    def __init__(self) -> None:
        self.events = []

    def record_event(self, *, event_type: str, payload):
        self.events.append({"event_type": event_type, "payload": payload})
        return "audit_test"


class RequestDocumentAccessUseCaseTest(unittest.TestCase):
    def test_creates_approved_temporary_access_request_with_audit_evidence(self):
        audit_logger = FakeAuditLogger()
        access_request_repository = FakeAccessRequestRepository()
        use_case = self._use_case(
            document_repository=FakeDocumentRepository(),
            access_request_repository=access_request_repository,
            audit_logger=audit_logger,
        )

        result = use_case.run(
            doc_id="DOC_BLOCKED",
            user=AuthContextDto(person_id="P007"),
            request=CreateAccessRequestDto(
                reason="Necesito validar comisiones para la propuesta comercial.",
                duration_hours=24,
            ),
        )

        self.assertIsNotNone(result)
        assert result is not None
        self.assertEqual(result.status, "APPROVED")
        self.assertEqual(result.requested_access_level, "READ")
        self.assertEqual(result.override_type, "JUSTIFIED_ACCESS_REQUEST")
        self.assertEqual(result.audit_id, "audit_test")
        self.assertEqual(result.approval_mode, "DEMO_AUTO_APPROVED")
        self.assertIsInstance(access_request_repository.saved_request, AccessRequest)
        self.assertEqual(access_request_repository.saved_request.request_id, result.request_id)
        self.assertEqual(access_request_repository.saved_request.status, "APPROVED")
        self.assertEqual(audit_logger.events[0]["event_type"], "document_access_request_auto_approved")
        self.assertEqual(audit_logger.events[0]["payload"]["doc_id"], "DOC_BLOCKED")
        self.assertEqual(audit_logger.events[0]["payload"]["duration_hours"], 24)

    def test_rejects_unknown_user(self):
        use_case = self._use_case(document_repository=FakeDocumentRepository(unknown_user=True))

        with self.assertRaises(PermissionError):
            use_case.run(
                doc_id="DOC_BLOCKED",
                user=AuthContextDto(person_id="P404"),
                request=CreateAccessRequestDto(reason="Necesito validar comisiones.", duration_hours=1),
            )

    def test_rejects_documents_that_are_already_accessible(self):
        use_case = self._use_case(document_repository=FakeDocumentRepository(already_allowed=True))

        with self.assertRaises(ValueError):
            use_case.run(
                doc_id="DOC_VISIBLE",
                user=AuthContextDto(person_id="P007"),
                request=CreateAccessRequestDto(reason="Necesito validar comisiones.", duration_hours=1),
            )

    def test_returns_none_when_document_does_not_exist(self):
        use_case = self._use_case(document_repository=FakeDocumentRepository(missing_document=True))

        result = use_case.run(
            doc_id="MISSING",
            user=AuthContextDto(person_id="P007"),
            request=CreateAccessRequestDto(reason="Necesito validar comisiones.", duration_hours=1),
        )

        self.assertIsNone(result)

    def _use_case(
        self,
        *,
        document_repository: DocumentRepository | None = None,
        access_request_repository: AccessRequestRepository | None = None,
        audit_logger: AuditLogger | None = None,
    ) -> RequestDocumentAccessUseCase:
        return RequestDocumentAccessUseCase(
            document_repository=document_repository or FakeDocumentRepository(),
            access_request_repository=access_request_repository or FakeAccessRequestRepository(),
            audit_logger=audit_logger or FakeAuditLogger(),
            access_policy_service=AccessPolicyService(),
        )


if __name__ == "__main__":
    unittest.main()
