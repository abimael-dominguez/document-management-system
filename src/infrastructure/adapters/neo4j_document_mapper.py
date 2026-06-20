"""Mapper from Neo4j rows to domain document candidates."""

from __future__ import annotations

import json
from typing import Any

from src.domain.entities.access_facts import AccessFacts
from src.domain.entities.access_override import AccessOverride
from src.domain.entities.document_candidate import DocumentCandidate
from src.domain.entities.org_access_policy import OrgAccessPolicy
from src.domain.entities.topic_ref import TopicRef


class Neo4jDocumentMapper:
    """Convert Neo4j dictionaries into pure domain entities with typed metadata."""

    def candidate_from_row(self, row: dict[str, Any]) -> DocumentCandidate:
        """Return a document candidate with typed topics, access facts, tags, and metadata_extra."""

        return DocumentCandidate(
            doc_id=row["doc_id"],
            title=row["title"],
            abstract=row.get("abstract"),
            file_name=row.get("file_name"),
            url=row.get("url"),
            file_type=row.get("file_type"),
            version=row.get("version"),
            domain_id=row.get("domain_id"),
            domain_name=row.get("domain_name"),
            department_id=row.get("department_id"),
            department_name=row.get("department_name"),
            collection_id=row.get("collection_id"),
            collection_name=row.get("collection_name"),
            sensitivity_level=row.get("sensitivity_level"),
            compliance_policy=row.get("compliance_policy"),
            lifecycle_status=row.get("lifecycle_status"),
            legal_hold=row.get("legal_hold"),
            is_externally_visible=row.get("is_externally_visible"),
            review_required=row.get("review_required"),
            source_system=row.get("source_system"),
            source_path=row.get("source_path"),
            encryption_method=row.get("encryption_method"),
            tags=self._tags_from_row(row),
            metadata_extra=self._metadata_extra_from_row(row),
            query_match_score=row.get("query_match_score"),
            semantic_score=row.get("semantic_score"),
            hybrid_score=row.get("hybrid_score"),
            retrieval_sources=self._retrieval_sources_from_row(row),
            title_content_match_score=row.get("title_content_match_score"),
            created_at=row.get("created_at"),
            last_modified_at=row.get("last_modified_at"),
            view_count=row.get("view_count"),
            avg_rating=row.get("avg_rating"),
            review_count=row.get("review_count"),
            topics=self._topics_from_row(row),
            owners=self._people_from_row(row, "owners"),
            authors=self._people_from_row(row, "authors"),
            access_facts=AccessFacts(
                individual_access=row.get("individual_access"),
                overrides=self._overrides_from_row(row),
                org_policies=self._org_policies_from_row(row),
            ),
        )

    def _tags_from_row(self, row: dict[str, Any]) -> list[str]:
        """Parse tags from Neo4j list values or serialized CSV cells."""

        tags = row.get("tags") or []
        if isinstance(tags, str):
            try:
                parsed = json.loads(tags)
            except json.JSONDecodeError:
                parsed = [item.strip() for item in tags.split("|") if item.strip()]
            tags = parsed
        return [str(item) for item in tags if str(item).strip()]

    def _metadata_extra_from_row(self, row: dict[str, Any]) -> dict[str, Any]:
        """Parse optional metadata_extra JSON while tolerating legacy empty values."""

        metadata = row.get("metadata_extra") or {}
        if isinstance(metadata, str):
            try:
                parsed = json.loads(metadata)
            except json.JSONDecodeError:
                return {}
            return parsed if isinstance(parsed, dict) else {}
        return metadata if isinstance(metadata, dict) else {}

    def _retrieval_sources_from_row(self, row: dict[str, Any]) -> list[str]:
        sources = row.get("retrieval_sources") or []
        if isinstance(sources, str):
            try:
                parsed = json.loads(sources)
            except json.JSONDecodeError:
                parsed = [item.strip() for item in sources.split("|") if item.strip()]
            sources = parsed
        return [str(item) for item in sources if str(item).strip()]

    def _topics_from_row(self, row: dict[str, Any]) -> list[TopicRef]:
        return [
            TopicRef(
                topic_id=item["topic_id"],
                topic_name=item.get("topic_name"),
                topic_slug=item.get("topic_slug"),
            )
            for item in row.get("topics", [])
            if item.get("topic_id")
        ]

    def _people_from_row(self, row: dict[str, Any], key: str) -> list[dict[str, str | None]]:
        return [
            {
                "person_id": item["person_id"],
                "name": item.get("name"),
                "email": item.get("email"),
                "role": item.get("role"),
            }
            for item in row.get(key, [])
            if item and item.get("person_id")
        ]

    def _overrides_from_row(self, row: dict[str, Any]) -> list[AccessOverride]:
        return [
            AccessOverride(
                override_id=item["override_id"],
                override_type=item.get("override_type"),
                access_level=item.get("access_level"),
                reason=item.get("reason"),
                approved_by=item.get("approved_by"),
                valid_from=item.get("valid_from"),
                valid_until=item.get("valid_until"),
                active=item.get("active"),
                request_id=item.get("request_id"),
                request_status=item.get("request_status"),
                audit_id=item.get("audit_id"),
                approval_mode=item.get("approval_mode"),
            )
            for item in row.get("overrides", [])
            if item.get("override_id")
        ]

    def _org_policies_from_row(self, row: dict[str, Any]) -> list[OrgAccessPolicy]:
        return [
            OrgAccessPolicy(
                policy=item["policy"],
                org_level=item.get("org_level"),
                org_id=item["org_id"],
            )
            for item in row.get("org_policies", [])
            if item.get("policy") and item.get("org_id")
        ]
