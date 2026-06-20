"""Graph-based document recommendation candidate."""

from __future__ import annotations

from dataclasses import dataclass, field

from src.domain.entities.document_candidate import DocumentCandidate
from src.domain.entities.topic_ref import TopicRef


@dataclass(frozen=True)
class GraphRecommendationCandidate:
    """Document candidate plus graph analytics used to explain the recommendation."""

    document: DocumentCandidate
    shared_topic_count: int = 0
    jaccard_score: float = 0.0
    cosine_score: float = 0.0
    recommender_score: float = 0.0
    recommendation_type: str = "Relacionado directo"
    shared_topics: list[TopicRef] = field(default_factory=list)
    differentiator_topics: list[TopicRef] = field(default_factory=list)

    def __post_init__(self) -> None:
        object.__setattr__(self, "shared_topics", [self._topic(item) for item in self.shared_topics])
        object.__setattr__(self, "differentiator_topics", [self._topic(item) for item in self.differentiator_topics])

    def _topic(self, item: TopicRef | dict[str, str | None]) -> TopicRef:
        if isinstance(item, TopicRef):
            return item
        return TopicRef(
            topic_id=item["topic_id"],
            topic_name=item.get("topic_name"),
            topic_slug=item.get("topic_slug"),
        )
