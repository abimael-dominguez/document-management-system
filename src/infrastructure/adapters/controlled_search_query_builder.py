"""Controlled Cypher query builder for Search Level 1 document retrieval."""

from __future__ import annotations

import re
import unicodedata
from typing import Any

from src.application.dtos.search_debug_dto import SearchDebugQueryDto
from src.domain.entities.search_filters import SearchFilters
from src.domain.entities.user_context import UserContext


class ControlledSearchQueryBuilder:
    """Build parameterized Neo4j queries for catalog, metadata, and ABAC-safe search."""

    def search_query(self) -> str:
        """Return the controlled document search Cypher template with metadata filters."""

        return self._base_cypher(
            """
            WHERE (size($domain_ids) = 0 OR domain.domain_id IN $domain_ids)
              AND (size($collection_ids) = 0 OR collection.collection_id IN $collection_ids)
              AND (size($sensitivity_levels) = 0 OR d.sensitivity_level IN $sensitivity_levels)
              AND (size($file_types) = 0 OR d.file_type IN $file_types)
              AND (size($compliance_policies) = 0 OR d.compliance_policy IN $compliance_policies)
              AND (size($lifecycle_statuses) = 0 OR d.lifecycle_status IN $lifecycle_statuses)
              AND (size($source_systems) = 0 OR d.source_system IN $source_systems)
              AND (size($encryption_methods) = 0 OR d.encryption_method IN $encryption_methods)
              AND ($legal_hold IS NULL OR d.legal_hold = $legal_hold)
              AND ($is_externally_visible IS NULL OR d.is_externally_visible = $is_externally_visible)
              AND ($review_required IS NULL OR d.review_required = $review_required)
              AND (size($tags) = 0 OR any(tag IN $tags WHERE tag IN coalesce(d.tags, [])))
            OPTIONAL MATCH (d)-[:HAS_TOPIC]->(topic:Topic)
            WITH d, domain, collection, department,
                 collect(DISTINCT topic {
                   .topic_id,
                   .topic_name,
                   .topic_slug
                 }) AS topics
            WHERE (size($topic_ids) = 0
               OR any(item IN topics WHERE item.topic_id IN $topic_ids))
              AND (size($free_text_terms) = 0
                   OR any(term IN $free_text_terms WHERE
                     toLower(d.title) CONTAINS term
                     OR toLower(coalesce(d.file_name, "")) CONTAINS term
                     OR toLower(coalesce(d.abstract, "")) CONTAINS term
                     OR toLower(coalesce(d.source_path, "")) CONTAINS term
                     OR any(tag IN coalesce(d.tags, []) WHERE toLower(tag) CONTAINS term)
                     OR any(item IN topics WHERE
                         toLower(coalesce(item.topic_name, "")) CONTAINS term
                         OR toLower(coalesce(item.topic_slug, "")) CONTAINS term
                         OR toLower(coalesce(item.topic_id, "")) CONTAINS term
                     )
                   ))
            """,
            "LIMIT $limit",
        )

    def document_query(self) -> str:
        """Return the controlled document detail Cypher template."""

        return self._base_cypher(
            """
            WHERE d.doc_id = $doc_id
            OPTIONAL MATCH (d)-[:HAS_TOPIC]->(topic:Topic)
            WITH d, domain, collection, department,
                 collect(DISTINCT topic {
                   .topic_id,
                   .topic_name,
                   .topic_slug
                 }) AS topics
            """,
            "",
        )

    def params(self, *, filters: SearchFilters, user: UserContext, limit: int) -> dict[str, Any]:
        """Return query parameters for search, metadata filters, and debug output."""

        return {
            "person_id": user.person_id,
            "org_values": list(user.org_values()),
            "topic_ids": filters.topic_ids,
            "domain_id": filters.domain_id,
            "domain_ids": self._combined_values(filters.domain_id, filters.domain_ids),
            "collection_id": filters.collection_id,
            "collection_ids": self._combined_values(filters.collection_id, filters.collection_ids),
            "sensitivity_level": filters.sensitivity_level,
            "sensitivity_levels": self._combined_values(filters.sensitivity_level, filters.sensitivity_levels),
            "file_type": filters.file_type,
            "file_types": self._combined_values(filters.file_type, filters.file_types),
            "compliance_policy": filters.compliance_policy,
            "compliance_policies": self._combined_values(filters.compliance_policy, filters.compliance_policies),
            "lifecycle_status": filters.lifecycle_status,
            "lifecycle_statuses": self._combined_values(filters.lifecycle_status, filters.lifecycle_statuses),
            "source_system": filters.source_system,
            "source_systems": self._combined_values(filters.source_system, filters.source_systems),
            "encryption_method": filters.encryption_method,
            "encryption_methods": self._combined_values(filters.encryption_method, filters.encryption_methods),
            "tags": filters.tags,
            "legal_hold": filters.legal_hold,
            "is_externally_visible": filters.is_externally_visible,
            "review_required": filters.review_required,
            "free_text": filters.free_text.lower() if filters.free_text else None,
            "free_text_terms": self.free_text_terms(filters.free_text),
            "limit": limit,
        }

    def describe(self, *, filters: SearchFilters, user: UserContext, limit: int) -> SearchDebugQueryDto:
        """Return a debug DTO for the controlled search query."""

        return SearchDebugQueryDto(
            query_name="search_level1_document_search",
            query_language="cypher",
            query_code=self.search_query(),
            parameters=self.params(filters=filters, user=user, limit=limit),
        )

    def _combined_values(self, singular: str | None, values: list[str]) -> list[str]:
        combined: list[str] = []
        for value in [singular, *values]:
            if value and value not in combined:
                combined.append(value)
        return combined

    def free_text_terms(self, free_text: str | None) -> list[str]:
        """Extract useful text terms for controlled fallback retrieval."""

        if not free_text:
            return []
        stopwords = {
            "buscar",
            "busca",
            "documento",
            "documentos",
            "muestra",
            "muestrame",
            "sobre",
            "para",
            "con",
            "del",
            "los",
            "las",
            "una",
            "unos",
            "unas",
            "que",
        }
        terms = []
        for term in re.findall(r"\w+", free_text.lower()):
            normalized = self._ascii_fold(term)
            if len(normalized) < 4 or normalized in stopwords:
                continue
            candidates = [term]
            if normalized != term:
                candidates.append(normalized)
            candidates.extend(self._singular_text_terms(normalized))
            for candidate in candidates:
                if candidate not in terms:
                    terms.append(candidate)
        return terms[:8]

    def _base_cypher(self, filter_block: str, suffix: str) -> str:
        return f"""
        MATCH (d:Document)
        OPTIONAL MATCH (d)-[:BELONGS_TO_DOMAIN]->(domain:Domain)
        OPTIONAL MATCH (d)-[:IN_COLLECTION]->(collection:Collection)
        OPTIONAL MATCH (d)-[:BELONGS_TO_DEPT]->(department:Department)
        WITH d, domain, collection, department
        {filter_block}
        OPTIONAL MATCH (p:Person {{person_id: $person_id}})
        OPTIONAL MATCH (p)-[direct:HAS_ACCESS]->(d)
        OPTIONAL MATCH (p)-[override:ACCESS_OVERRIDE]->(d)
        WITH d, domain, collection, department, topics, direct,
             collect(DISTINCT override {{
               .override_id,
               .override_type,
               .access_level,
               .reason,
               .approved_by,
               .valid_from,
               .valid_until,
               .active,
               .request_id,
               .request_status,
               .audit_id,
               .approval_mode
             }}) AS overrides
        OPTIONAL MATCH (d)-[policy:ORG_ACCESS_POLICY]->(org:OrgUnit)
        WITH d, domain, collection, department, topics, direct, overrides,
             collect(DISTINCT CASE
               WHEN org.org_id IN $org_values THEN policy {{
               .policy,
               .org_level,
               org_id: org.org_id
               }}
               ELSE null
             END) AS org_policies
        OPTIONAL MATCH (d)-[:OWNED_BY]->(owner:Person)
        OPTIONAL MATCH (d)-[:AUTHORED_BY]->(author:Person)
        WITH d, domain, collection, department, topics, direct, overrides, org_policies,
             collect(DISTINCT owner {{
               .person_id,
               .name,
               .email,
               .role
             }}) AS owners,
             collect(DISTINCT author {{
               .person_id,
               .name,
               .email,
               .role
             }}) AS authors
        RETURN d.doc_id AS doc_id,
               d.title AS title,
               d.abstract AS abstract,
               d.file_name AS file_name,
               d.url AS url,
               d.file_type AS file_type,
               d.version AS version,
               domain.domain_id AS domain_id,
               domain.domain_name AS domain_name,
               department.dept_id AS department_id,
               department.dept_name AS department_name,
               collection.collection_id AS collection_id,
               collection.collection_name AS collection_name,
               d.sensitivity_level AS sensitivity_level,
               d.compliance_policy AS compliance_policy,
               d.lifecycle_status AS lifecycle_status,
               d.legal_hold AS legal_hold,
               d.is_externally_visible AS is_externally_visible,
               d.review_required AS review_required,
               d.source_system AS source_system,
               d.source_path AS source_path,
               d.encryption_method AS encryption_method,
               d.tags AS tags,
               d.metadata_extra AS metadata_extra,
               d.title_content_match_score AS title_content_match_score,
               d.created_at AS created_at,
               d.last_modified_at AS last_modified_at,
               d.view_count AS view_count,
               d.avg_rating AS avg_rating,
               d.review_count AS review_count,
               topics AS topics,
               owners AS owners,
               authors AS authors,
               direct.access_level AS individual_access,
               overrides AS overrides,
               org_policies AS org_policies
        ORDER BY d.title_content_match_score DESC, d.last_modified_at DESC, d.doc_id
        {suffix}
        """

    def _ascii_fold(self, value: str) -> str:
        return "".join(
            character
            for character in unicodedata.normalize("NFD", value)
            if unicodedata.category(character) != "Mn"
        )

    def _singular_text_terms(self, term: str) -> list[str]:
        variants: list[str] = []
        if term.endswith("s") and len(term) > 4:
            variants.append(term[:-1])
        if term.endswith("es") and len(term) > 5:
            variants.append(term[:-2])
        deduped: list[str] = []
        for variant in variants:
            if len(variant) >= 4 and variant not in deduped:
                deduped.append(variant)
        return deduped
