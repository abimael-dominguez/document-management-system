"""Mapper from domain document candidates to response DTOs."""

from __future__ import annotations

from src.application.dtos.document_result_dto import AccessDecisionDto, DocumentResultDto, PersonRefDto
from src.domain.entities.document_candidate import DocumentCandidate
from src.domain.entities.topic_ref import TopicRef


class DocumentResultMapper:
    """Convert domain document candidates into API-safe DTOs."""

    def to_result(self, candidate: DocumentCandidate) -> DocumentResultDto:
        """Return a result DTO, redacting blocked hits before they leave the API."""

        decision = candidate.access_decision
        if not decision:
            raise RuntimeError("Authorized candidate missing access decision.")
        if not decision.allowed:
            return self._to_redacted_result(candidate)
        return DocumentResultDto(
            doc_id=candidate.doc_id,
            title=candidate.title,
            abstract=candidate.abstract,
            file_name=candidate.file_name,
            url=candidate.url,
            file_type=candidate.file_type,
            version=candidate.version,
            domain_id=candidate.domain_id,
            domain_name=candidate.domain_name,
            department_id=candidate.department_id,
            department_name=candidate.department_name,
            collection_id=candidate.collection_id,
            collection_name=candidate.collection_name,
            sensitivity_level=candidate.sensitivity_level,
            compliance_policy=candidate.compliance_policy,
            lifecycle_status=candidate.lifecycle_status,
            legal_hold=candidate.legal_hold,
            is_externally_visible=candidate.is_externally_visible,
            review_required=candidate.review_required,
            source_system=candidate.source_system,
            source_path=candidate.source_path,
            encryption_method=candidate.encryption_method,
            tags=candidate.tags,
            metadata_extra=candidate.metadata_extra,
            query_match_score=candidate.query_match_score,
            semantic_score=candidate.semantic_score,
            hybrid_score=candidate.hybrid_score,
            retrieval_sources=candidate.retrieval_sources,
            title_content_match_score=candidate.title_content_match_score,
            created_at=candidate.created_at,
            last_modified_at=candidate.last_modified_at,
            view_count=candidate.view_count,
            avg_rating=candidate.avg_rating,
            review_count=candidate.review_count,
            topics=[self._topic_to_dict(topic) for topic in candidate.topics],
            owners=[self._person_to_dto(person) for person in candidate.owners],
            authors=[self._person_to_dto(person) for person in candidate.authors],
            rank_score=candidate.rank_score,
            access=AccessDecisionDto(
                decision=decision.decision,
                reason=decision.reason,
                access_level=decision.access_level,
                override_id=decision.override_id,
                override_type=decision.override_type,
                request_id=decision.request_id,
                request_status=decision.request_status,
                valid_from=decision.valid_from,
                valid_until=decision.valid_until,
                approved_by=decision.approved_by,
                audit_id=decision.audit_id,
                approval_mode=decision.approval_mode,
            ),
        )

    def _to_redacted_result(self, candidate: DocumentCandidate) -> DocumentResultDto:
        decision = candidate.access_decision
        if not decision:
            raise RuntimeError("Redacted candidate missing access decision.")
        return DocumentResultDto(
            doc_id=candidate.doc_id,
            title=candidate.title,
            abstract=None,
            file_name=None,
            url=None,
            file_type=candidate.file_type,
            version=candidate.version,
            domain_id=candidate.domain_id,
            domain_name=candidate.domain_name,
            department_id=candidate.department_id,
            department_name=candidate.department_name,
            collection_id=candidate.collection_id,
            collection_name=candidate.collection_name,
            sensitivity_level=candidate.sensitivity_level,
            compliance_policy=candidate.compliance_policy,
            lifecycle_status=candidate.lifecycle_status,
            legal_hold=None,
            is_externally_visible=None,
            review_required=None,
            source_system=None,
            source_path=None,
            encryption_method=None,
            tags=[],
            metadata_extra={},
            query_match_score=candidate.query_match_score,
            semantic_score=candidate.semantic_score,
            hybrid_score=candidate.hybrid_score,
            retrieval_sources=candidate.retrieval_sources,
            title_content_match_score=candidate.title_content_match_score,
            created_at=candidate.created_at,
            last_modified_at=candidate.last_modified_at,
            view_count=None,
            avg_rating=None,
            review_count=None,
            topics=[self._topic_to_dict(topic) for topic in candidate.topics],
            owners=[],
            authors=[],
            rank_score=candidate.rank_score,
            access=AccessDecisionDto(
                decision="BLOCKED",
                reason="Your current permissions do not allow opening this document.",
                access_level=None,
            ),
            is_redacted=True,
        )

    def _topic_to_dict(self, topic: TopicRef) -> dict[str, str | None]:
        return {
            "topic_id": topic.topic_id,
            "topic_name": topic.topic_name,
            "topic_slug": topic.topic_slug,
        }

    def _person_to_dto(self, person: dict[str, str | None]) -> PersonRefDto:
        return PersonRefDto(
            person_id=person.get("person_id") or "",
            name=person.get("name"),
            email=person.get("email"),
            role=person.get("role"),
        )
