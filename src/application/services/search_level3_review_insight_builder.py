"""Build safe review insights for Search Level 3 synthesis."""

from __future__ import annotations

from src.application.dtos.auth_context_dto import AuthContextDto
from src.application.dtos.search_level2_evidence_dto import SearchLevel2EvidenceDocumentDto
from src.application.dtos.search_level3_dto import SearchLevel3ReviewInsightDto
from src.application.interfaces.document_reviews_reader import DocumentReviewsReader


class SearchLevel3ReviewInsightBuilder:
    """Fetch authorized review summaries for visible SL2 evidence."""

    def __init__(self, *, reviews_reader: DocumentReviewsReader) -> None:
        self._reviews_reader = reviews_reader

    def build(
        self,
        *,
        documents: list[SearchLevel2EvidenceDocumentDto],
        user: AuthContextDto,
        include_reviews: bool,
    ) -> list[SearchLevel3ReviewInsightDto]:
        """Return review insights without exposing individual review text."""

        insights: list[SearchLevel3ReviewInsightDto] = []
        for document in documents:
            if not include_reviews:
                insights.append(self._unavailable(document=document, status="disabled"))
                continue
            reviews = self._reviews_reader.run(
                doc_id=document.doc_id,
                user=user,
                sort="most_helpful",
                limit=1,
            )
            if not reviews:
                insights.append(self._unavailable(document=document, status="unavailable"))
                continue
            insights.append(
                SearchLevel3ReviewInsightDto(
                    doc_id=document.doc_id,
                    title=document.title,
                    summary_text=reviews.summary.summary_text,
                    avg_rating=reviews.avg_rating,
                    review_count=reviews.review_count,
                    topics=[
                        topic.topic_name
                        for topic in reviews.topics
                        if topic.topic_name
                    ],
                    status=reviews.summary.status,
                )
            )
        return insights

    def _unavailable(
        self,
        *,
        document: SearchLevel2EvidenceDocumentDto,
        status: str,
    ) -> SearchLevel3ReviewInsightDto:
        return SearchLevel3ReviewInsightDto(
            doc_id=document.doc_id,
            title=document.title,
            status=status,
        )
