"""Shared authorization helpers for document review use cases."""

from __future__ import annotations

from dataclasses import dataclass

from src.application.dtos.auth_context_dto import AuthContextDto
from src.application.interfaces.document_repository import DocumentRepository
from src.domain.entities.access_decision import AccessDecision
from src.domain.entities.document_candidate import DocumentCandidate
from src.domain.entities.user_context import UserContext
from src.domain.exceptions.access_denied import AccessDeniedError
from src.domain.exceptions.review_errors import ReviewWriteNotAllowedError
from src.domain.services.access_policy_service import AccessPolicyService


REVIEW_WRITE_ACCESS_LEVELS = {"COMMENT", "WRITE", "REVIEW", "PUBLISH", "OWNER", "ADMIN"}


@dataclass(frozen=True)
class ReviewAuthorizationResult:
    """Trusted user, document and effective access decision."""

    trusted_user: UserContext
    document: DocumentCandidate
    decision: AccessDecision


class ReviewAuthorization:
    """Resolve document ABAC before exposing or mutating reviews."""

    def __init__(
        self,
        *,
        document_repository: DocumentRepository,
        access_policy_service: AccessPolicyService,
    ) -> None:
        self._document_repository = document_repository
        self._access_policy_service = access_policy_service

    def require_read(self, *, doc_id: str, user: AuthContextDto) -> ReviewAuthorizationResult | None:
        """Return authorization context if the user can read the document."""

        trusted_user = self._document_repository.get_user_context(person_id=user.person_id)
        if not trusted_user:
            raise PermissionError("Unknown or inactive Bindex user.")

        document = self._document_repository.get_document(doc_id=doc_id, user=trusted_user)
        if not document:
            return None

        decision = self._access_policy_service.resolve(trusted_user, document.access_facts)
        if not decision.allowed:
            raise AccessDeniedError(decision.reason)

        return ReviewAuthorizationResult(
            trusted_user=trusted_user,
            document=document,
            decision=decision,
        )

    def require_review_write(self, *, doc_id: str, user: AuthContextDto) -> ReviewAuthorizationResult | None:
        """Return authorization context if the user can create a review."""

        authorization = self.require_read(doc_id=doc_id, user=user)
        if not authorization:
            return None
        if authorization.decision.access_level not in REVIEW_WRITE_ACCESS_LEVELS:
            raise ReviewWriteNotAllowedError("User access level cannot create document reviews.")
        return authorization
