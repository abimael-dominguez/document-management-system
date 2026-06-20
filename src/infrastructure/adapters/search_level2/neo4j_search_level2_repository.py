"""Neo4j adapter dedicated to Search Level 2 semantic retrieval and vector sync."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from src.application.dtos.search_debug_dto import SearchDebugQueryDto
from src.application.interfaces.search_level2_embedding_sync_repository import (
    SearchLevel2EmbeddingSource,
    SearchLevel2EmbeddingSyncRepository,
    SearchLevel2EmbeddingUpdate,
)
from src.application.interfaces.search_level2_semantic_repository import SearchLevel2SemanticRepository
from src.domain.entities.document_candidate import DocumentCandidate
from src.domain.entities.search_filters import SearchFilters
from src.domain.entities.user_context import UserContext
from src.infrastructure.adapters.controlled_search_query_builder import ControlledSearchQueryBuilder
from src.infrastructure.adapters.neo4j_document_mapper import Neo4jDocumentMapper


class Neo4jSearchLevel2Repository(
    SearchLevel2SemanticRepository,
    SearchLevel2EmbeddingSyncRepository,
):
    """Read and write Search Level 2 vector data through parameterized Neo4j queries."""

    def __init__(
        self,
        *,
        driver: Any,
        database: str | None = None,
        query_builder: ControlledSearchQueryBuilder | None = None,
        document_mapper: Neo4jDocumentMapper | None = None,
    ) -> None:
        self._driver = driver
        self._database = database
        self._query_builder = query_builder or ControlledSearchQueryBuilder()
        self._document_mapper = document_mapper or Neo4jDocumentMapper()

    def search_semantic_candidates(
        self,
        *,
        query_vector: list[float],
        filters: SearchFilters,
        user: UserContext,
        limit: int,
    ) -> list[DocumentCandidate]:
        """Return semantic candidates from Neo4j vector search."""

        params = self._query_builder.params(filters=filters, user=user, limit=limit)
        params["query_vector"] = query_vector
        params["candidate_limit"] = max(limit * 4, limit)
        with self._driver.session(database=self._database) as session:
            rows = session.run(self._semantic_query(), **params).data()
        return [self._document_mapper.candidate_from_row(row) for row in rows]

    def describe_semantic_search_query(
        self,
        *,
        filters: SearchFilters,
        user: UserContext,
        limit: int,
        dimensions: int,
    ) -> SearchDebugQueryDto:
        """Return semantic retrieval diagnostics without exposing query vectors."""

        params = self._query_builder.params(filters=filters, user=user, limit=limit)
        params["query_vector"] = f"<{dimensions} dimensions>"
        params["candidate_limit"] = max(limit * 4, limit)
        return SearchDebugQueryDto(
            query_name="search_level2_semantic_vector_search",
            query_language="cypher",
            query_code=self._semantic_query(),
            parameters=params,
        )

    def list_embedding_sources(
        self,
        *,
        content_types: list[str],
        model: str,
        dimensions: int,
        limit: int,
        force: bool = False,
    ) -> list[SearchLevel2EmbeddingSource]:
        """Return embedding manifest rows that need Search Level 2 vectors."""

        with self._driver.session(database=self._database) as session:
            rows = session.run(
                self._embedding_sources_query(force=force),
                content_types=content_types,
                model=model,
                dimensions=dimensions,
                limit=limit,
            ).data()
        return [
            SearchLevel2EmbeddingSource(
                embedding_id=row["embedding_id"],
                doc_id=row["doc_id"],
                content_type=row["content_type"],
                source_text=row["source_text"],
                source_text_hash=row.get("source_text_hash"),
                content_fingerprint=row.get("content_fingerprint"),
                dirty_reason=row.get("dirty_reason"),
            )
            for row in rows
        ]

    def upsert_embedding_vectors(self, *, updates: list[SearchLevel2EmbeddingUpdate]) -> int:
        """Persist Search Level 2 vectors into `EmbeddingVector` nodes."""

        rows = [asdict(update) for update in updates]
        with self._driver.session(database=self._database) as session:
            summary = session.run(
                """
                UNWIND $rows AS row
                MATCH (embedding:Embedding {embedding_id: row.embedding_id})
                MERGE (vector:EmbeddingVector {embedding_id: row.embedding_id})
                SET vector.vector = row.vector,
                    vector.vector_dims = row.vector_dims,
                    vector.vector_status = "ready",
                    vector.vector_generated_at = row.vector_generated_at,
                    vector.embedding_model = row.embedding_model,
                    vector.embedding_version = row.embedding_version,
                    vector.vector_store = "neo4j",
                    vector.vector_id = row.embedding_id
                MERGE (embedding)-[:HAS_VECTOR]->(vector)
                WITH embedding, vector, row
                OPTIONAL MATCH (document:Document {doc_id: embedding.doc_id})
                FOREACH (_ IN CASE WHEN document IS NULL THEN [] ELSE [1] END |
                  MERGE (document)-[:HAS_EMBEDDING]->(embedding)
                )
                SET embedding.embedding_model = row.embedding_model,
                    embedding.embedding_version = row.embedding_version,
                    embedding.embedding_updated_at = row.vector_generated_at
                REMOVE embedding.dirty_reason
                RETURN count(vector) AS updated_count
                """,
                rows=rows,
            ).single()
        return int(summary["updated_count"] if summary else 0)

    def ensure_embedding_vector_index(self, *, dimensions: int, similarity_function: str = "cosine") -> None:
        """Create Neo4j vector index for Search Level 2 embeddings when supported."""

        vector_dimensions = max(1, int(dimensions))
        vector_similarity = similarity_function if similarity_function in {"cosine", "euclidean"} else "cosine"
        with self._driver.session(database=self._database) as session:
            session.run(
                f"""
                CREATE VECTOR INDEX bindex_search_level2_embedding_vector IF NOT EXISTS
                FOR (vector:EmbeddingVector) ON (vector.vector)
                OPTIONS {{indexConfig: {{
                  `vector.dimensions`: {vector_dimensions},
                  `vector.similarity_function`: "{vector_similarity}"
                }}}}
                """,
            ).consume()

    def _embedding_sources_query(self, *, force: bool) -> str:
        force_filter = "true" if force else """
        vector IS NULL
        OR coalesce(vector.vector_status, "pending") <> "ready"
        OR coalesce(vector.embedding_model, "") <> $model
        OR coalesce(vector.vector_dims, 0) <> $dimensions
        OR coalesce(embedding.dirty_reason, "") IN [
          "initial_load",
          "content_changed",
          "model_upgrade",
          "on_demand",
          "hot_document",
          "scheduled_refresh"
        ]
        """
        return f"""
        MATCH (embedding:Embedding)
        WHERE embedding.content_type IN $content_types
          AND coalesce(embedding.source_text, "") <> ""
        OPTIONAL MATCH (embedding)-[:HAS_VECTOR]->(vector:EmbeddingVector)
        WITH embedding, vector
        WHERE {force_filter}
        RETURN embedding.embedding_id AS embedding_id,
               embedding.doc_id AS doc_id,
               embedding.content_type AS content_type,
               embedding.source_text AS source_text,
               embedding.source_text_hash AS source_text_hash,
               embedding.content_fingerprint AS content_fingerprint,
               embedding.dirty_reason AS dirty_reason
        ORDER BY coalesce(embedding.priority_score, 0) DESC, embedding.embedding_id
        LIMIT $limit
        """

    def _semantic_query(self) -> str:
        return """
        CALL db.index.vector.queryNodes(
          "bindex_search_level2_embedding_vector",
          $candidate_limit,
          $query_vector
        )
        YIELD node AS vector, score
        MATCH (embedding:Embedding)-[:HAS_VECTOR]->(vector)
        MATCH (d:Document {doc_id: embedding.doc_id})
        OPTIONAL MATCH (d)-[:BELONGS_TO_DOMAIN]->(domain:Domain)
        OPTIONAL MATCH (d)-[:IN_COLLECTION]->(collection:Collection)
        OPTIONAL MATCH (d)-[:BELONGS_TO_DEPT]->(department:Department)
        WITH d, domain, collection, department, score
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
        WITH d, domain, collection, department, max(score) AS semantic_score,
             collect(DISTINCT topic {
               .topic_id,
               .topic_name,
               .topic_slug
             }) AS topics
        WHERE (size($topic_ids) = 0
           OR any(item IN topics WHERE item.topic_id IN $topic_ids))
        OPTIONAL MATCH (p:Person {person_id: $person_id})
        OPTIONAL MATCH (p)-[direct:HAS_ACCESS]->(d)
        OPTIONAL MATCH (p)-[override:ACCESS_OVERRIDE]->(d)
        WITH d, domain, collection, department, topics, semantic_score, direct,
             collect(DISTINCT override {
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
             }) AS overrides
        OPTIONAL MATCH (d)-[policy:ORG_ACCESS_POLICY]->(org:OrgUnit)
        WITH d, domain, collection, department, topics, semantic_score, direct, overrides,
             collect(DISTINCT CASE
               WHEN org.org_id IN $org_values THEN policy {
                 .policy,
                 .org_level,
                 org_id: org.org_id
               }
               ELSE null
             END) AS org_policies
        OPTIONAL MATCH (d)-[:OWNED_BY]->(owner:Person)
        OPTIONAL MATCH (d)-[:AUTHORED_BY]->(author:Person)
        WITH d, domain, collection, department, topics, semantic_score, direct, overrides, org_policies,
             collect(DISTINCT owner {
               .person_id,
               .name,
               .email,
               .role
             }) AS owners,
             collect(DISTINCT author {
               .person_id,
               .name,
               .email,
               .role
             }) AS authors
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
               round(10000.0 * semantic_score) / 10000.0 AS semantic_score,
               ["semantic"] AS retrieval_sources,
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
        ORDER BY semantic_score DESC, d.title_content_match_score DESC, d.doc_id
        LIMIT $limit
        """
