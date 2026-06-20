"""Topic reference attached to a document candidate."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class TopicRef:
    """Catalog-backed topic metadata used by ranking and responses."""

    topic_id: str
    topic_name: str | None = None
    topic_slug: str | None = None
