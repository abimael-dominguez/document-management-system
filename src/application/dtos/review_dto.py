"""Review DTOs exposed by Bindex document review endpoints."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


ReviewVoteValue = Literal["HELPFUL", "NOT_HELPFUL"]
ReviewSort = Literal["most_helpful", "most_recent", "highest_rating", "lowest_rating"]
ReviewReportReason = Literal["SENSITIVE_CONTENT", "INCORRECT", "OBSOLETE", "INAPPROPRIATE", "OTHER"]


class ReviewAuthorDto(BaseModel):
    """Safe reviewer identity shown in the frontend."""

    person_id: str
    name: str | None = None


class ReviewTopicDto(BaseModel):
    """Topic or entity extracted from user reviews."""

    review_topic_id: str
    topic_name: str
    topic_slug: str | None = None
    topic_type: str | None = None
    mention_count: int = 0


class ReviewSummaryDto(BaseModel):
    """Batch-owned summary of all reviews for one document."""

    summary_id: str | None = None
    summary_text: str | None = None
    generated_at: str | None = None
    source: str | None = None
    status: str = "pending"
    model_version: str | None = None


class RatingBucketDto(BaseModel):
    """Number of reviews for one rounded rating bucket."""

    rating: int
    count: int


class ReviewDto(BaseModel):
    """One document review with StackOverflow-style voting metadata."""

    review_id: str
    doc_id: str
    reviewer: ReviewAuthorDto
    rating: float
    review_text: str
    reviewed_at: str
    updated_at: str | None = None
    review_source: str = "human"
    review_status: str = "active"
    helpful_count: int = 0
    not_helpful_count: int = 0
    review_score: int = 0
    current_user_vote: ReviewVoteValue | None = None
    topics: list[ReviewTopicDto] = Field(default_factory=list)


class DocumentReviewsDto(BaseModel):
    """Reviews payload for the selected document inspector tab."""

    doc_id: str
    avg_rating: float = 0.0
    review_count: int = 0
    rating_distribution: list[RatingBucketDto] = Field(default_factory=list)
    summary: ReviewSummaryDto = Field(default_factory=ReviewSummaryDto)
    topics: list[ReviewTopicDto] = Field(default_factory=list)
    reviews: list[ReviewDto] = Field(default_factory=list)
    next_cursor: str | None = None


class CreateReviewRequestDto(BaseModel):
    """Request to create a human review for one document."""

    rating: float = Field(ge=1, le=5)
    review_text: str = Field(min_length=10, max_length=4000)


class SetReviewVoteRequestDto(BaseModel):
    """Request to upvote or downvote a review."""

    vote_value: str


class CreateReviewReportRequestDto(BaseModel):
    """Request to flag a review for moderation without changing document access."""

    reason_type: ReviewReportReason = "OTHER"
    reason: str = Field(min_length=10, max_length=1000)


class ReviewReportDto(BaseModel):
    """Audited moderation signal created when a user reports a review."""

    report_id: str
    review_id: str
    doc_id: str
    reporter_person_id: str
    reason_type: ReviewReportReason
    reason: str
    status: str = "OPEN"
    created_at: str


class ReviewContextDto(BaseModel):
    """Small review lookup used for authorization before vote mutations."""

    review_id: str
    doc_id: str
    reviewer_person_id: str | None = None
