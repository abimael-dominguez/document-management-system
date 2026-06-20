"""Use case for creating document reviews."""

from __future__ import annotations

from src.application.dtos.auth_context_dto import AuthContextDto
from src.application.dtos.review_dto import CreateReviewRequestDto, ReviewDto
from src.application.interfaces.review_repository import ReviewRepository
from src.application.use_cases.review_authorization import ReviewAuthorization


class CreateDocumentReviewUseCase:
    """Create a human review when the user has review-capable access."""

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
        doc_id: str,
        user: AuthContextDto,
        request: CreateReviewRequestDto,
    ) -> ReviewDto | None:
        """Create a review for a document, or return None if the document is missing."""

        authorization = self._review_authorization.require_review_write(doc_id=doc_id, user=user)
        if not authorization:
            return None
        return self._review_repository.create_review(
            doc_id=doc_id,
            reviewer=authorization.trusted_user,
            rating=request.rating,
            review_text=request.review_text,
        )
