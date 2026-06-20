"""Use case for StackOverflow-style review voting."""

from __future__ import annotations

from typing import cast

from src.application.dtos.auth_context_dto import AuthContextDto
from src.application.dtos.review_dto import ReviewDto, ReviewVoteValue, SetReviewVoteRequestDto
from src.application.interfaces.review_repository import ReviewRepository
from src.application.use_cases.review_authorization import ReviewAuthorization
from src.domain.exceptions.review_errors import (
    InvalidReviewVoteValueError,
    ReviewNotFoundError,
    ReviewSelfVoteNotAllowedError,
)


class SetReviewVoteUseCase:
    """Create or update one user's vote for a review."""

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
        request: SetReviewVoteRequestDto,
    ) -> ReviewDto:
        """Set the current user's HELPFUL or NOT_HELPFUL vote."""

        vote_value = request.vote_value.strip().upper()
        if vote_value not in {"HELPFUL", "NOT_HELPFUL"}:
            raise InvalidReviewVoteValueError("vote_value must be HELPFUL or NOT_HELPFUL.")
        review_context = self._review_repository.get_review_context(review_id=review_id)
        if not review_context:
            raise ReviewNotFoundError("Review does not exist.")
        authorization = self._review_authorization.require_read(doc_id=review_context.doc_id, user=user)
        if not authorization:
            raise ReviewNotFoundError("Review document does not exist.")
        if review_context.reviewer_person_id == authorization.trusted_user.person_id:
            raise ReviewSelfVoteNotAllowedError("Users cannot vote on their own reviews.")
        return self._review_repository.set_review_vote(
            review_id=review_id,
            voter=authorization.trusted_user,
            vote_value=cast(ReviewVoteValue, vote_value),
        )
