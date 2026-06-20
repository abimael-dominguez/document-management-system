"""Application port for document reviews and review votes."""

from __future__ import annotations

from abc import ABC, abstractmethod

from src.application.dtos.review_dto import (
    DocumentReviewsDto,
    ReviewContextDto,
    ReviewDto,
    ReviewReportDto,
    ReviewReportReason,
    ReviewSort,
    ReviewVoteValue,
)
from src.domain.entities.user_context import UserContext


class ReviewRepository(ABC):
    """Read and mutate review graph data through controlled repository methods."""

    @abstractmethod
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
        """Return review aggregate and paginated review cards for a document."""

    @abstractmethod
    def create_review(
        self,
        *,
        doc_id: str,
        reviewer: UserContext,
        rating: float,
        review_text: str,
    ) -> ReviewDto:
        """Create a human review and update document review aggregates."""

    @abstractmethod
    def get_review_context(self, *, review_id: str) -> ReviewContextDto | None:
        """Return the document and reviewer for one review."""

    @abstractmethod
    def set_review_vote(
        self,
        *,
        review_id: str,
        voter: UserContext,
        vote_value: ReviewVoteValue,
    ) -> ReviewDto:
        """Create or update the current user's vote for one review."""

    @abstractmethod
    def delete_review_vote(
        self,
        *,
        review_id: str,
        voter: UserContext,
    ) -> ReviewDto:
        """Remove the current user's vote for one review."""

    @abstractmethod
    def report_review(
        self,
        *,
        review_id: str,
        doc_id: str,
        reporter: UserContext,
        reason_type: ReviewReportReason,
        reason: str,
    ) -> ReviewReportDto:
        """Create an audited moderation report without changing review visibility."""
