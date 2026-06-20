"""Application port for authorized document review reads."""

from __future__ import annotations

from abc import ABC, abstractmethod

from src.application.dtos.auth_context_dto import AuthContextDto
from src.application.dtos.review_dto import DocumentReviewsDto, ReviewSort


class DocumentReviewsReader(ABC):
    """Read review aggregates after document access has been resolved."""

    @abstractmethod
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
        """Return authorized reviews or None when the user cannot read them."""
