"""Use case for protected document detail retrieval."""

from __future__ import annotations

from dataclasses import replace

from src.application.dtos.auth_context_dto import AuthContextDto
from src.application.dtos.document_result_dto import DocumentResultDto
from src.application.interfaces.document_repository import DocumentRepository
from src.application.mappers.document_result_mapper import DocumentResultMapper
from src.domain.exceptions.access_denied import AccessDeniedError
from src.domain.services.access_policy_service import AccessPolicyService


class GetDocumentDetailUseCase:
    """Load one document after resolving effective ABAC access."""

    def __init__(
        self,
        *,
        document_repository: DocumentRepository,
        access_policy_service: AccessPolicyService,
        document_result_mapper: DocumentResultMapper,
    ) -> None:
        self._document_repository = document_repository
        self._access_policy_service = access_policy_service
        self._document_result_mapper = document_result_mapper

    def run(self, *, doc_id: str, user: AuthContextDto) -> DocumentResultDto | None:
        """Return an authorized document, or raise if access is denied."""

        trusted_user = self._document_repository.get_user_context(person_id=user.person_id)
        if not trusted_user:
            raise PermissionError("Unknown or inactive Bindex user.")

        candidate = self._document_repository.get_document(doc_id=doc_id, user=trusted_user)
        if not candidate:
            return None

        decision = self._access_policy_service.resolve(trusted_user, candidate.access_facts)
        if not decision.allowed:
            raise AccessDeniedError(decision.reason)

        return self._document_result_mapper.to_result(replace(candidate, access_decision=decision))
