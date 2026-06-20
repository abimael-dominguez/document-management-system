"""Use case for protected review retrieval."""

from __future__ import annotations

from src.application.dtos.auth_context_dto import AuthContextDto
from src.application.dtos.review_dto import DocumentReviewsDto, ReviewSort
from src.application.interfaces.document_reviews_reader import DocumentReviewsReader
from src.application.interfaces.review_repository import ReviewRepository
from src.application.use_cases.review_authorization import ReviewAuthorization


class ListDocumentReviewsUseCase(DocumentReviewsReader):
    """Return document reviews after resolving read access."""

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
        sort: ReviewSort = "most_helpful",
        query: str | None = None,
        topic_id: str | None = None,
        limit: int = 20,
        cursor: str | None = None,
    ) -> DocumentReviewsDto | None:
        """Return reviews for an authorized document."""

        authorization = self._review_authorization.require_read(doc_id=doc_id, user=user)
        if not authorization:
            return None
        return self._review_repository.list_document_reviews(
            doc_id=doc_id,
            person_id=authorization.trusted_user.person_id,
            sort=sort,
            query=query,
            topic_id=topic_id,
            limit=limit,
            cursor=cursor,
        )
