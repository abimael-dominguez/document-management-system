"""Use case for audited review moderation reports."""

from __future__ import annotations

from src.application.dtos.auth_context_dto import AuthContextDto
from src.application.dtos.review_dto import CreateReviewReportRequestDto, ReviewReportDto
from src.application.interfaces.review_repository import ReviewRepository
from src.application.use_cases.review_authorization import ReviewAuthorization
from src.domain.exceptions.review_errors import ReviewNotFoundError


class ReportReviewUseCase:
    """Create a non-destructive report for a review visible to the user."""

    def __init__(
        self,
        *,
        review_repository: ReviewRepository,
        review_authorization: ReviewAuthorization,
    ) -> None:
        self._review_repository = review_repository
        self._review_authorization = review_authorization

    def run(
        self,
        *,
        review_id: str,
        user: AuthContextDto,
        request: CreateReviewReportRequestDto,
    ) -> ReviewReportDto:
        """Report a visible review while preserving the review until moderation acts."""

        review_context = self._review_repository.get_review_context(review_id=review_id)
        if not review_context:
            raise ReviewNotFoundError("Review does not exist.")
        authorization = self._review_authorization.require_read(doc_id=review_context.doc_id, user=user)
        if not authorization:
            raise ReviewNotFoundError("Review document does not exist.")
        return self._review_repository.report_review(
            review_id=review_id,
            doc_id=review_context.doc_id,
            reporter=authorization.trusted_user,
            reason_type=request.reason_type,
            reason=request.reason.strip(),
        )
