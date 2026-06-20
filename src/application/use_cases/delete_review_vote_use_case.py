"""Use case for removing a review vote."""

from __future__ import annotations

from src.application.dtos.auth_context_dto import AuthContextDto
from src.application.dtos.review_dto import ReviewDto
from src.application.interfaces.review_repository import ReviewRepository
from src.application.use_cases.review_authorization import ReviewAuthorization
from src.domain.exceptions.review_errors import ReviewNotFoundError


class DeleteReviewVoteUseCase:
    """Remove the current user's vote from one review."""

    def __init__(
        self,
        *,
        review_repository: ReviewRepository,
        review_authorization: ReviewAuthorization,
    ) -> None:
        self._review_repository = review_repository
        self._review_authorization = review_authorization

    def run(self, *, review_id: str, user: AuthContextDto) -> ReviewDto:
        """Delete the current user's vote if the review is visible."""

        review_context = self._review_repository.get_review_context(review_id=review_id)
        if not review_context:
            raise ReviewNotFoundError("Review does not exist.")
        authorization = self._review_authorization.require_read(doc_id=review_context.doc_id, user=user)
        if not authorization:
            raise ReviewNotFoundError("Review document does not exist.")
        return self._review_repository.delete_review_vote(
            review_id=review_id,
            voter=authorization.trusted_user,
        )
