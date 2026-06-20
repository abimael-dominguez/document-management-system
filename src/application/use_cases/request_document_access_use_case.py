"""Use case for temporary, audited access to a blocked document."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import uuid4

from src.application.dtos.access_request_dto import AccessRequestDto, CreateAccessRequestDto
from src.application.dtos.auth_context_dto import AuthContextDto
from src.application.interfaces.access_request_repository import AccessRequestRepository
from src.application.interfaces.audit_logger import AuditLogger
from src.application.interfaces.document_repository import DocumentRepository
from src.domain.entities.access_request import AccessRequest
from src.domain.services.access_policy_service import AccessPolicyService


DEMO_AUTO_APPROVER = "BINDEX_DEMO_AUTO_APPROVER"
DEMO_APPROVAL_MODE = "DEMO_AUTO_APPROVED"


class RequestDocumentAccessUseCase:
    """Grant temporary READ access through an audited request workflow.

    This iteration intentionally auto-approves valid requests to make the demo
    actionable end-to-end. It still writes the same evidence a production
    workflow needs: requester, document, justification, approver, validity
    window, request status, override id and audit id.
    """

    def __init__(
        self,
        *,
        document_repository: DocumentRepository,
        access_request_repository: AccessRequestRepository,
        audit_logger: AuditLogger,
        access_policy_service: AccessPolicyService,
    ) -> None:
        self._document_repository = document_repository
        self._access_request_repository = access_request_repository
        self._audit_logger = audit_logger
        self._access_policy_service = access_policy_service

    def run(
        self,
        *,
        doc_id: str,
        user: AuthContextDto,
        request: CreateAccessRequestDto,
    ) -> AccessRequestDto | None:
        """Create a temporary override for a blocked document.

        The method refuses unknown users and documents that are already
        accessible. Existing active overrides are naturally respected by the
        access policy service, so expired overrides stop granting access without
        a cleanup job.
        """

        trusted_user = self._document_repository.get_user_context(person_id=user.person_id)
        if not trusted_user:
            raise PermissionError("Unknown or inactive Bindex user.")

        document = self._document_repository.get_document(doc_id=doc_id, user=trusted_user)
        if not document:
            return None

        current_decision = self._access_policy_service.resolve(trusted_user, document.access_facts)
        if current_decision.allowed:
            raise ValueError("Document is already accessible for this user.")

        now = datetime.now(timezone.utc).replace(microsecond=0)
        valid_until = now + timedelta(hours=request.duration_hours)
        request_id = f"access_req_{uuid4().hex}"
        override_id = f"override_{uuid4().hex}"
        audit_id = self._audit_logger.record_event(
            event_type="document_access_request_auto_approved",
            payload={
                "request_id": request_id,
                "override_id": override_id,
                "doc_id": doc_id,
                "person_id": trusted_user.person_id,
                "requested_access_level": request.requested_access_level,
                "override_type": request.override_type,
                "duration_hours": request.duration_hours,
                "valid_from": now.isoformat(),
                "valid_until": valid_until.isoformat(),
                "reason": request.reason,
                "approval_mode": DEMO_APPROVAL_MODE,
                "approved_by": DEMO_AUTO_APPROVER,
                "previous_access_decision": current_decision.decision,
            },
        )
        record = AccessRequest(
            request_id=request_id,
            doc_id=doc_id,
            person_id=trusted_user.person_id,
            status="APPROVED",
            requested_access_level=request.requested_access_level,
            override_type=request.override_type,
            reason=request.reason,
            duration_hours=request.duration_hours,
            created_at=now.isoformat(),
            decided_at=now.isoformat(),
            approved_by=DEMO_AUTO_APPROVER,
            valid_from=now.isoformat(),
            valid_until=valid_until.isoformat(),
            override_id=override_id,
            audit_id=audit_id,
            approval_mode=DEMO_APPROVAL_MODE,
            message="Temporary READ access approved and audited for the selected document.",
        )
        saved_request = self._access_request_repository.create_approved_access_request(request=record)
        return self._to_dto(saved_request) if saved_request else None

    def _to_dto(self, request: AccessRequest) -> AccessRequestDto:
        return AccessRequestDto(
            request_id=request.request_id,
            doc_id=request.doc_id,
            person_id=request.person_id,
            status=request.status,
            requested_access_level=request.requested_access_level,
            override_type=request.override_type,
            reason=request.reason,
            duration_hours=request.duration_hours,
            created_at=request.created_at,
            decided_at=request.decided_at,
            approved_by=request.approved_by,
            valid_from=request.valid_from,
            valid_until=request.valid_until,
            override_id=request.override_id,
            audit_id=request.audit_id,
            approval_mode=request.approval_mode,
            message=request.message,
        )
