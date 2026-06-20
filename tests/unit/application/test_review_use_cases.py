"""Tests for review authorization use cases."""

from __future__ import annotations

import unittest

from src.application.dtos.auth_context_dto import AuthContextDto
from src.application.dtos.review_dto import (
    CreateReviewReportRequestDto,
    CreateReviewRequestDto,
    DocumentReviewsDto,
    ReviewAuthorDto,
    ReviewContextDto,
    ReviewDto,
    ReviewReportDto,
    ReviewReportReason,
    ReviewSort,
    ReviewVoteValue,
    SetReviewVoteRequestDto,
)
from src.application.dtos.search_debug_dto import SearchDebugQueryDto
from src.application.interfaces.document_repository import DocumentRepository
from src.application.interfaces.review_repository import ReviewRepository
from src.application.use_cases.create_document_review_use_case import CreateDocumentReviewUseCase
from src.application.use_cases.report_review_use_case import ReportReviewUseCase
from src.application.use_cases.review_authorization import ReviewAuthorization
from src.application.use_cases.set_review_vote_use_case import SetReviewVoteUseCase
from src.domain.entities.access_facts import AccessFacts
from src.domain.entities.document_candidate import DocumentCandidate
from src.domain.entities.search_filters import SearchFilters
from src.domain.entities.user_context import UserContext
from src.domain.exceptions.review_errors import ReviewSelfVoteNotAllowedError, ReviewWriteNotAllowedError
from src.domain.services.access_policy_service import AccessPolicyService


class FakeDocumentRepository(DocumentRepository):
    def __init__(self, *, access_level: str) -> None:
        self.access_level = access_level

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
            title="Documento",
            access_facts=AccessFacts(individual_access=self.access_level),
        )

    def get_user_context(self, *, person_id: str) -> UserContext | None:
        return UserContext(person_id=person_id)


class FakeReviewRepository(ReviewRepository):
    def __init__(self, *, reviewer_person_id: str = "P_RESPONSABLE_TBD") -> None:
        self.reviewer_person_id = reviewer_person_id
        self.reported_reason_type: ReviewReportReason | None = None
        self.reported_reason: str | None = None

    def list_document_reviews(
        self,
        *,
        doc_id: str,
        person_id: str,
        sort: ReviewSort,
        query: str | None,
        topic_id: str | None,
        limit: int,
        cursor: str | None,
    ) -> DocumentReviewsDto:
        return DocumentReviewsDto(doc_id=doc_id)

    def create_review(
        self,
        *,
        doc_id: str,
        reviewer: UserContext,
        rating: float,
        review_text: str,
    ) -> ReviewDto:
        return ReviewDto(
            review_id="REV_NEW",
            doc_id=doc_id,
            reviewer=ReviewAuthorDto(person_id=reviewer.person_id),
            rating=rating,
            review_text=review_text,
            reviewed_at="2026-05-18T00:00:00+00:00",
        )

    def get_review_context(self, *, review_id: str) -> ReviewContextDto | None:
        return ReviewContextDto(
            review_id=review_id,
            doc_id="DOC001",
            reviewer_person_id=self.reviewer_person_id,
        )

    def set_review_vote(
        self,
        *,
        review_id: str,
        voter: UserContext,
        vote_value: ReviewVoteValue,
    ) -> ReviewDto:
        return ReviewDto(
            review_id=review_id,
            doc_id="DOC001",
            reviewer=ReviewAuthorDto(person_id=self.reviewer_person_id),
            rating=4,
            review_text="Review votada",
            reviewed_at="2026-05-18T00:00:00+00:00",
            current_user_vote=vote_value,
        )

    def delete_review_vote(self, *, review_id: str, voter: UserContext) -> ReviewDto:
        return self.set_review_vote(review_id=review_id, voter=voter, vote_value="HELPFUL")

    def report_review(
        self,
        *,
        review_id: str,
        doc_id: str,
        reporter: UserContext,
        reason_type: ReviewReportReason,
        reason: str,
    ) -> ReviewReportDto:
        self.reported_reason_type = reason_type
        self.reported_reason = reason
        return ReviewReportDto(
            report_id="review_report_test",
            review_id=review_id,
            doc_id=doc_id,
            reporter_person_id=reporter.person_id,
            reason_type=reason_type,
            reason=reason,
            created_at="2026-06-01T12:00:00+00:00",
        )


class ReviewUseCasesTest(unittest.TestCase):
    def test_read_access_cannot_create_review(self):
        authorization = ReviewAuthorization(
            document_repository=FakeDocumentRepository(access_level="READ"),
            access_policy_service=AccessPolicyService(),
        )
        use_case = CreateDocumentReviewUseCase(
            review_repository=FakeReviewRepository(),
            review_authorization=authorization,
        )

        with self.assertRaises(ReviewWriteNotAllowedError):
            use_case.run(
                doc_id="DOC001",
                user=AuthContextDto(person_id="P007"),
                request=CreateReviewRequestDto(rating=4, review_text="Review con detalle suficiente."),
            )

    def test_users_cannot_vote_on_own_review(self):
        authorization = ReviewAuthorization(
            document_repository=FakeDocumentRepository(access_level="READ"),
            access_policy_service=AccessPolicyService(),
        )
        use_case = SetReviewVoteUseCase(
            review_repository=FakeReviewRepository(reviewer_person_id="P007"),
            review_authorization=authorization,
        )

        with self.assertRaises(ReviewSelfVoteNotAllowedError):
            use_case.run(
                review_id="REV001",
                user=AuthContextDto(person_id="P007"),
                request=SetReviewVoteRequestDto(vote_value="HELPFUL"),
            )

    def test_read_access_can_report_review_without_hiding_it(self):
        repository = FakeReviewRepository()
        authorization = ReviewAuthorization(
            document_repository=FakeDocumentRepository(access_level="READ"),
            access_policy_service=AccessPolicyService(),
        )
        use_case = ReportReviewUseCase(
            review_repository=repository,
            review_authorization=authorization,
        )

        report = use_case.run(
            review_id="REV001",
            user=AuthContextDto(person_id="P007"),
            request=CreateReviewReportRequestDto(
                reason_type="SENSITIVE_CONTENT",
                reason="La review parece mencionar información sensible.",
            ),
        )

        self.assertEqual(report.report_id, "review_report_test")
        self.assertEqual(report.status, "OPEN")
        self.assertEqual(repository.reported_reason_type, "SENSITIVE_CONTENT")
        self.assertEqual(repository.reported_reason, "La review parece mencionar información sensible.")


if __name__ == "__main__":
    unittest.main()
