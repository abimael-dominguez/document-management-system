"""Neo4j adapter for controlled document and review retrieval."""

from __future__ import annotations

from dataclasses import asdict
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from src.application.dtos.catalog_context_dto import (
    CatalogContextDto,
    CollectionCatalogItemDto,
    DepartmentCatalogItemDto,
    DomainCatalogItemDto,
    TopicCatalogItemDto,
)
from src.application.dtos.review_dto import (
    DocumentReviewsDto,
    RatingBucketDto,
    ReviewAuthorDto,
    ReviewContextDto,
    ReviewDto,
    ReviewReportDto,
    ReviewReportReason,
    ReviewSort,
    ReviewSummaryDto,
    ReviewTopicDto,
    ReviewVoteValue,
)
from src.application.dtos.search_debug_dto import SearchDebugQueryDto
from src.application.interfaces.access_request_repository import AccessRequestRepository
from src.application.interfaces.catalog_provider import CatalogProvider
from src.application.interfaces.document_repository import DocumentRepository
from src.application.interfaces.graph_recommendation_repository import GraphRecommendationRepository
from src.application.interfaces.review_repository import ReviewRepository
from src.application.interfaces.security_alert_repository import SecurityAlertRepository
from src.domain.entities.access_request import AccessRequest
from src.domain.entities.document_candidate import DocumentCandidate
from src.domain.entities.graph_recommendation_candidate import GraphRecommendationCandidate
from src.domain.entities.search_filters import SearchFilters
from src.domain.entities.security_alert import SecurityAlert
from src.domain.entities.topic_ref import TopicRef
from src.domain.entities.user_context import UserContext
from src.infrastructure.adapters.controlled_search_query_builder import ControlledSearchQueryBuilder
from src.infrastructure.adapters.neo4j_document_mapper import Neo4jDocumentMapper


class Neo4jDocumentRepository(
    DocumentRepository,
    ReviewRepository,
    GraphRecommendationRepository,
    AccessRequestRepository,
    SecurityAlertRepository,
    CatalogProvider,
):
    """Read Bindex graph data and metadata catalogs through parameterized Cypher templates."""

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

    def get_search_context(self) -> CatalogContextDto:
        """Return controlled catalog values available in Neo4j, including source metadata values."""

        with self._driver.session(database=self._database) as session:
            topics = session.run(
                """
                MATCH (t:Topic)
                RETURN t.topic_id AS topic_id,
                       t.topic_name AS topic_name,
                       t.topic_slug AS topic_slug
                ORDER BY topic_name
                """
            ).data()
            domains = session.run(
                """
                MATCH (d:Domain)
                RETURN d.domain_id AS domain_id,
                       d.domain_name AS domain_name
                ORDER BY domain_name
                """
            ).data()
            collections = session.run(
                """
                MATCH (c:Collection)
                RETURN c.collection_id AS collection_id,
                       c.collection_name AS collection_name
                ORDER BY collection_name
                """
            ).data()
            departments = session.run(
                """
                MATCH (d:Department)
                RETURN d.dept_id AS dept_id,
                       d.dept_name AS dept_name
                ORDER BY dept_name
                """
            ).data()
            metadata = session.run(
                """
                MATCH (d:Document)
                RETURN collect(DISTINCT d.sensitivity_level) AS sensitivity_levels,
                       collect(DISTINCT d.file_type) AS file_types,
                       collect(DISTINCT d.compliance_policy) AS compliance_policies,
                       collect(DISTINCT d.lifecycle_status) AS lifecycle_statuses,
                       collect(DISTINCT d.source_system) AS source_systems,
                       collect(DISTINCT d.encryption_method) AS encryption_methods
                """
            ).single()
            tags = session.run(
                """
                MATCH (d:Document)
                UNWIND coalesce(d.tags, []) AS tag
                RETURN collect(DISTINCT tag) AS tags
                """
            ).single()
        tag_values = tags["tags"] if tags else []

        return CatalogContextDto(
            topics=[TopicCatalogItemDto(**row) for row in topics],
            domains=[DomainCatalogItemDto(**row) for row in domains],
            collections=[CollectionCatalogItemDto(**row) for row in collections],
            departments=[DepartmentCatalogItemDto(**row) for row in departments],
            sensitivity_levels=sorted(value for value in metadata["sensitivity_levels"] if value),
            file_types=sorted(value for value in metadata["file_types"] if value),
            compliance_policies=sorted(value for value in metadata["compliance_policies"] if value),
            lifecycle_statuses=sorted(value for value in metadata["lifecycle_statuses"] if value),
            source_systems=sorted(value for value in metadata["source_systems"] if value),
            encryption_methods=sorted(value for value in metadata["encryption_methods"] if value),
            tags=sorted(value for value in tag_values if value),
        )

    def get_user_context(self, *, person_id: str) -> UserContext | None:
        """Load trusted organization values for a user."""

        with self._driver.session(database=self._database) as session:
            record = session.run(
                """
                MATCH (p:Person {person_id: $person_id})
                RETURN p.person_id AS person_id,
                       p.organization_area AS organization_area,
                       p.organization_unit AS organization_unit,
                       p.organization_subunit AS organization_subunit
                """,
                person_id=person_id,
            ).single()
        if not record:
            return None
        return UserContext(**record.data())

    def search_candidates(
        self,
        *,
        filters: SearchFilters,
        user: UserContext,
        limit: int,
    ) -> list[DocumentCandidate]:
        """Return candidate documents and access facts."""

        params = self._query_builder.params(filters=filters, user=user, limit=limit)
        with self._driver.session(database=self._database) as session:
            rows = session.run(self._query_builder.search_query(), **params).data()
        return [self._document_mapper.candidate_from_row(row) for row in rows]

    def describe_search_query(
        self,
        *,
        filters: SearchFilters,
        user: UserContext,
        limit: int,
    ) -> SearchDebugQueryDto:
        """Return the same provider query template and parameters used for search."""

        return self._query_builder.describe(filters=filters, user=user, limit=limit)

    def get_document(self, *, doc_id: str, user: UserContext) -> DocumentCandidate | None:
        """Return one document with access facts."""

        filters = SearchFilters()
        params = self._query_builder.params(filters=filters, user=user, limit=1)
        params["doc_id"] = doc_id
        with self._driver.session(database=self._database) as session:
            record = session.run(self._query_builder.document_query(), **params).single()
        return self._document_mapper.candidate_from_row(record.data()) if record else None

    def create_approved_access_request(self, *, request: AccessRequest) -> AccessRequest | None:
        """Persist an approved temporary access request and active override.

        The override is a normal ACCESS_OVERRIDE relationship, so the existing
        ABAC resolver enforces valid_from/valid_until and ignores it after
        expiration without special-case query logic.
        """

        request_props = asdict(request)
        override_props = {
            "override_id": request.override_id,
            "override_type": request.override_type,
            "access_level": request.requested_access_level,
            "reason": request.reason,
            "approved_by": request.approved_by,
            "valid_from": request.valid_from,
            "valid_until": request.valid_until,
            "active": True,
            "request_id": request.request_id,
            "request_status": request.status,
            "audit_id": request.audit_id,
            "approval_mode": request.approval_mode,
            "created_at": request.created_at,
        }
        with self._driver.session(database=self._database) as session:
            record = session.run(
                """
                MATCH (p:Person {person_id: $person_id})
                MATCH (d:Document {doc_id: $doc_id})
                CREATE (accessRequest:AccessRequest)
                SET accessRequest = $request_props
                MERGE (p)-[:REQUESTED_ACCESS]->(accessRequest)
                MERGE (accessRequest)-[:REQUESTS_ACCESS_TO]->(d)
                CREATE (p)-[override:ACCESS_OVERRIDE]->(d)
                SET override = $override_props
                RETURN accessRequest.request_id AS request_id
                """,
                person_id=request.person_id,
                doc_id=request.doc_id,
                request_props=request_props,
                override_props=override_props,
            ).single()
        return request if record else None

    def create_security_alert(self, *, alert: SecurityAlert) -> SecurityAlert | None:
        """Persist a guardrail alert and link it to the triggering person when known."""

        with self._driver.session(database=self._database) as session:
            record = session.run(
                """
                CREATE (securityAlert:SecurityAlert)
                SET securityAlert = $alert_props
                WITH securityAlert
                OPTIONAL MATCH (p:Person {person_id: $person_id})
                FOREACH (_ IN CASE WHEN p IS NULL THEN [] ELSE [1] END |
                  MERGE (p)-[:TRIGGERED_ALERT]->(securityAlert)
                )
                RETURN securityAlert.alert_id AS alert_id
                """,
                person_id=alert.person_id,
                alert_props=asdict(alert),
            ).single()
        return alert if record else None

    def list_graph_recommendation_candidates(
        self,
        *,
        seed_doc_ids: list[str],
        excluded_doc_ids: list[str],
        user: UserContext,
        limit: int,
    ) -> list[GraphRecommendationCandidate]:
        """Return graph-neighborhood recommendations near the seed documents."""

        params = self._graph_recommendation_params(
            seed_doc_ids=seed_doc_ids,
            excluded_doc_ids=excluded_doc_ids,
            user=user,
        )
        with self._driver.session(database=self._database) as session:
            rows = session.run(self._graph_recommendation_query(limit), **params).data()
        return [self._graph_recommendation_from_row(row) for row in rows]

    def describe_graph_recommendation_query(
        self,
        *,
        seed_doc_ids: list[str],
        excluded_doc_ids: list[str],
        user: UserContext,
        limit: int,
    ) -> SearchDebugQueryDto:
        """Return graph recommendation query diagnostics."""

        return SearchDebugQueryDto(
            query_name="search_level1_graph_recommendations",
            query_language="cypher",
            query_code=self._graph_recommendation_query(limit),
            parameters=self._graph_recommendation_params(
                seed_doc_ids=seed_doc_ids,
                excluded_doc_ids=excluded_doc_ids,
                user=user,
            ),
        )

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
        """Return review aggregate and paginated reviews for one document."""

        limit = max(1, min(limit, 50))
        offset = self._cursor_to_offset(cursor)
        page_limit = limit + 1
        with self._driver.session(database=self._database) as session:
            aggregate = session.run(self._review_aggregate_query(), doc_id=doc_id).single()
            topic_rows = session.run(self._review_topics_query(), doc_id=doc_id).data()
            review_rows = session.run(
                self._reviews_query(sort),
                doc_id=doc_id,
                person_id=person_id,
                review_query=query.lower().strip() if query else None,
                topic_id=topic_id,
                limit=page_limit,
                offset=offset,
            ).data()

        has_next = len(review_rows) > limit
        review_rows = review_rows[:limit]
        aggregate_data = aggregate.data() if aggregate else {}
        return DocumentReviewsDto(
            doc_id=doc_id,
            avg_rating=float(aggregate_data.get("avg_rating") or 0.0),
            review_count=int(aggregate_data.get("review_count") or 0),
            rating_distribution=[
                RatingBucketDto(**item)
                for item in aggregate_data.get("rating_distribution", [])
            ],
            summary=self._summary_from_row(aggregate_data.get("summary")),
            topics=[self._topic_from_row(row) for row in topic_rows],
            reviews=[self._review_from_row(row) for row in review_rows],
            next_cursor=str(offset + limit) if has_next else None,
        )

    def create_review(
        self,
        *,
        doc_id: str,
        reviewer: UserContext,
        rating: float,
        review_text: str,
    ) -> ReviewDto:
        """Create a review and update materialized document review aggregates."""

        now = self._now()
        review_id = f"review_{uuid4().hex}"
        with self._driver.session(database=self._database) as session:
            session.run(
                """
                MATCH (d:Document {doc_id: $doc_id})
                MATCH (p:Person {person_id: $person_id})
                CREATE (r:Review {
                  review_id: $review_id,
                  doc_id: $doc_id,
                  reviewer_person_id: $person_id,
                  rating: $rating,
                  review_text: $review_text,
                  reviewed_at: $now,
                  updated_at: $now,
                  review_source: "human",
                  review_status: "active"
                })
                MERGE (p)-[:WROTE_REVIEW]->(r)
                MERGE (r)-[:REVIEWS]->(d)
                """,
                doc_id=doc_id,
                person_id=reviewer.person_id,
                review_id=review_id,
                rating=rating,
                review_text=review_text.strip(),
                now=now,
            )
            self._refresh_document_review_aggregates(session, doc_id)
            row = self._get_review_row(session, review_id=review_id, person_id=reviewer.person_id)
        return self._review_from_row(row)

    def get_review_context(self, *, review_id: str) -> ReviewContextDto | None:
        """Return one review's document and reviewer."""

        with self._driver.session(database=self._database) as session:
            record = session.run(
                """
                MATCH (r:Review {review_id: $review_id})-[:REVIEWS]->(d:Document)
                OPTIONAL MATCH (reviewer:Person)-[:WROTE_REVIEW]->(r)
                RETURN r.review_id AS review_id,
                       d.doc_id AS doc_id,
                       coalesce(reviewer.person_id, r.reviewer_person_id) AS reviewer_person_id
                """,
                review_id=review_id,
            ).single()
        return ReviewContextDto(**record.data()) if record else None

    def set_review_vote(
        self,
        *,
        review_id: str,
        voter: UserContext,
        vote_value: ReviewVoteValue,
    ) -> ReviewDto:
        """Create or update the current user's vote for a review."""

        now = self._now()
        with self._driver.session(database=self._database) as session:
            session.run(
                """
                MATCH (r:Review {review_id: $review_id})
                MATCH (p:Person {person_id: $person_id})
                MERGE (p)-[vote:VOTED_ON]->(r)
                  ON CREATE SET vote.vote_id = $vote_id,
                                vote.voted_at = $now
                SET vote.vote_value = $vote_value,
                    vote.updated_at = $now
                """,
                review_id=review_id,
                person_id=voter.person_id,
                vote_id=f"vote_{uuid4().hex}",
                vote_value=vote_value,
                now=now,
            )
            row = self._get_review_row(session, review_id=review_id, person_id=voter.person_id)
        return self._review_from_row(row)

    def delete_review_vote(
        self,
        *,
        review_id: str,
        voter: UserContext,
    ) -> ReviewDto:
        """Remove the current user's vote from a review."""

        with self._driver.session(database=self._database) as session:
            session.run(
                """
                MATCH (:Person {person_id: $person_id})-[vote:VOTED_ON]->(:Review {review_id: $review_id})
                DELETE vote
                """,
                review_id=review_id,
                person_id=voter.person_id,
            )
            row = self._get_review_row(session, review_id=review_id, person_id=voter.person_id)
        return self._review_from_row(row)

    def report_review(
        self,
        *,
        review_id: str,
        doc_id: str,
        reporter: UserContext,
        reason_type: ReviewReportReason,
        reason: str,
    ) -> ReviewReportDto:
        """Create an audited review report without hiding or mutating the review."""

        now = self._now()
        report_id = f"review_report_{uuid4().hex}"
        with self._driver.session(database=self._database) as session:
            record = session.run(
                """
                MATCH (r:Review {review_id: $review_id})-[:REVIEWS]->(d:Document {doc_id: $doc_id})
                MATCH (p:Person {person_id: $person_id})
                CREATE (report:ReviewReport {
                  report_id: $report_id,
                  review_id: $review_id,
                  doc_id: $doc_id,
                  reporter_person_id: $person_id,
                  reason_type: $reason_type,
                  reason: $reason,
                  status: "OPEN",
                  created_at: $now
                })
                MERGE (p)-[:REPORTED_REVIEW]->(report)
                MERGE (report)-[:REPORTS_REVIEW]->(r)
                RETURN report.report_id AS report_id,
                       report.review_id AS review_id,
                       report.doc_id AS doc_id,
                       report.reporter_person_id AS reporter_person_id,
                       report.reason_type AS reason_type,
                       report.reason AS reason,
                       report.status AS status,
                       report.created_at AS created_at
                """,
                review_id=review_id,
                doc_id=doc_id,
                person_id=reporter.person_id,
                report_id=report_id,
                reason_type=reason_type,
                reason=reason,
                now=now,
            ).single()
        return ReviewReportDto(**record.data())

    def _review_aggregate_query(self) -> str:
        return """
        MATCH (d:Document {doc_id: $doc_id})
        OPTIONAL MATCH (d)<-[:REVIEWS]-(r:Review)
        WHERE r IS NULL OR coalesce(r.review_status, "active") = "active"
        WITH d, collect(r) AS reviews
        OPTIONAL MATCH (summary:ReviewSummary)-[:SUMMARIZES_REVIEWS]->(d)
        WITH d, reviews, summary
        ORDER BY summary.generated_at DESC
        WITH d, reviews, head(collect(summary {
          .summary_id,
          .summary_text,
          .generated_at,
          .source,
          .status,
          .model_version
        })) AS summary
        WITH d, reviews, summary,
             CASE WHEN size(reviews) = 0 THEN 0.0
                  ELSE round(100.0 * reduce(total = 0.0, review IN reviews | total + toFloat(review.rating)) / size(reviews)) / 100.0
             END AS computed_avg_rating
        RETURN coalesce(d.avg_rating, computed_avg_rating) AS avg_rating,
               coalesce(d.review_count, size(reviews)) AS review_count,
               [rating IN [5, 4, 3, 2, 1] |
                 {
                   rating: rating,
                   count: size([review IN reviews WHERE toInteger(round(toFloat(review.rating))) = rating])
                 }
               ] AS rating_distribution,
               coalesce(summary, {status: "pending"}) AS summary
        """

    def _review_topics_query(self) -> str:
        return """
        MATCH (d:Document {doc_id: $doc_id})<-[:REVIEWS]-(r:Review)-[:MENTIONS_REVIEW_TOPIC]->(topic:ReviewTopic)
        WHERE coalesce(r.review_status, "active") = "active"
        RETURN topic.review_topic_id AS review_topic_id,
               topic.topic_name AS topic_name,
               topic.topic_slug AS topic_slug,
               topic.topic_type AS topic_type,
               count(DISTINCT r) AS mention_count
        ORDER BY mention_count DESC, topic_name
        LIMIT 12
        """

    def _reviews_query(self, sort: ReviewSort) -> str:
        order_by = {
            "most_helpful": "review_score DESC, helpful_count DESC, r.reviewed_at DESC, r.review_id",
            "most_recent": "r.reviewed_at DESC, review_score DESC, r.review_id",
            "highest_rating": "toFloat(r.rating) DESC, review_score DESC, r.reviewed_at DESC, r.review_id",
            "lowest_rating": "toFloat(r.rating) ASC, review_score DESC, r.reviewed_at DESC, r.review_id",
        }[sort]
        return f"""
        MATCH (d:Document {{doc_id: $doc_id}})<-[:REVIEWS]-(r:Review)
        WHERE coalesce(r.review_status, "active") = "active"
          AND ($review_query IS NULL OR toLower(coalesce(r.review_text, "")) CONTAINS $review_query)
        OPTIONAL MATCH (reviewer:Person)-[:WROTE_REVIEW]->(r)
        OPTIONAL MATCH (r)-[:MENTIONS_REVIEW_TOPIC]->(topic:ReviewTopic)
        WITH r, reviewer,
             collect(DISTINCT topic {{
               .review_topic_id,
               .topic_name,
               .topic_slug,
               .topic_type
             }}) AS topics
        WHERE $topic_id IS NULL OR any(topic IN topics WHERE topic.review_topic_id = $topic_id)
        OPTIONAL MATCH (r)<-[vote:VOTED_ON]-(voter:Person)
        WITH r, reviewer, topics,
             sum(CASE WHEN vote.vote_value = "HELPFUL" THEN 1 ELSE 0 END) AS helpful_count,
             sum(CASE WHEN vote.vote_value = "NOT_HELPFUL" THEN 1 ELSE 0 END) AS not_helpful_count,
             [value IN collect(CASE WHEN voter.person_id = $person_id THEN vote.vote_value ELSE null END)
              WHERE value IS NOT NULL][0] AS current_user_vote
        WITH r, reviewer, topics, helpful_count, not_helpful_count,
             helpful_count - not_helpful_count AS review_score,
             current_user_vote
        RETURN r.review_id AS review_id,
               r.doc_id AS doc_id,
               coalesce(reviewer.person_id, r.reviewer_person_id) AS reviewer_person_id,
               coalesce(reviewer.name, r.reviewer_person_id) AS reviewer_name,
               toFloat(r.rating) AS rating,
               r.review_text AS review_text,
               r.reviewed_at AS reviewed_at,
               r.updated_at AS updated_at,
               coalesce(r.review_source, "human") AS review_source,
               coalesce(r.review_status, "active") AS review_status,
               helpful_count AS helpful_count,
               not_helpful_count AS not_helpful_count,
               review_score AS review_score,
               current_user_vote AS current_user_vote,
               topics AS topics
        ORDER BY {order_by}
        SKIP $offset
        LIMIT $limit
        """

    def _get_review_row(self, session: Any, *, review_id: str, person_id: str) -> dict[str, Any]:
        record = session.run(
            """
            MATCH (r:Review {review_id: $review_id})-[:REVIEWS]->(d:Document)
            OPTIONAL MATCH (reviewer:Person)-[:WROTE_REVIEW]->(r)
            OPTIONAL MATCH (r)-[:MENTIONS_REVIEW_TOPIC]->(topic:ReviewTopic)
            WITH r, d, reviewer,
                 collect(DISTINCT topic {
                   .review_topic_id,
                   .topic_name,
                   .topic_slug,
                   .topic_type
                 }) AS topics
            OPTIONAL MATCH (r)<-[vote:VOTED_ON]-(voter:Person)
            WITH r, d, reviewer, topics,
                 sum(CASE WHEN vote.vote_value = "HELPFUL" THEN 1 ELSE 0 END) AS helpful_count,
                 sum(CASE WHEN vote.vote_value = "NOT_HELPFUL" THEN 1 ELSE 0 END) AS not_helpful_count,
                 [value IN collect(CASE WHEN voter.person_id = $person_id THEN vote.vote_value ELSE null END)
                  WHERE value IS NOT NULL][0] AS current_user_vote
            RETURN r.review_id AS review_id,
                   d.doc_id AS doc_id,
                   coalesce(reviewer.person_id, r.reviewer_person_id) AS reviewer_person_id,
                   coalesce(reviewer.name, r.reviewer_person_id) AS reviewer_name,
                   toFloat(r.rating) AS rating,
                   r.review_text AS review_text,
                   r.reviewed_at AS reviewed_at,
                   r.updated_at AS updated_at,
                   coalesce(r.review_source, "human") AS review_source,
                   coalesce(r.review_status, "active") AS review_status,
                   helpful_count AS helpful_count,
                   not_helpful_count AS not_helpful_count,
                   helpful_count - not_helpful_count AS review_score,
                   current_user_vote AS current_user_vote,
                   topics AS topics
            """,
            review_id=review_id,
            person_id=person_id,
        ).single()
        return record.data()

    def _graph_recommendation_query(self, limit: int) -> str:
        safe_limit = max(1, min(int(limit), 50))
        return f"""
        WITH $seed_doc_ids AS seedDocIds,
             $excluded_doc_ids AS excludedDocIds

        MATCH (seed:Document)-[:HAS_TOPIC]->(seedTopic:Topic)
        WHERE seed.doc_id IN seedDocIds
        WITH excludedDocIds, collect(DISTINCT seedTopic.topic_id) AS seedTopicIds

        MATCH (candidate:Document)-[:HAS_TOPIC]->(candidateTopic:Topic)
        WHERE NOT candidate.doc_id IN excludedDocIds
        OPTIONAL MATCH (candidate)-[:BELONGS_TO_DOMAIN]->(domain:Domain)
        OPTIONAL MATCH (candidate)-[:IN_COLLECTION]->(collection:Collection)
        OPTIONAL MATCH (candidate)-[:BELONGS_TO_DEPT]->(department:Department)
        WITH candidate, domain, collection, department, seedTopicIds,
             collect(DISTINCT candidateTopic {{
               .topic_id,
               .topic_name,
               .topic_slug
             }}) AS topics

        WITH candidate, domain, collection, department, seedTopicIds, topics,
             [topic IN topics WHERE topic.topic_id IN seedTopicIds] AS sharedTopics,
             [topic IN topics WHERE NOT topic.topic_id IN seedTopicIds] AS newTopics

        WITH candidate, domain, collection, department, topics, sharedTopics, newTopics,
             size(sharedTopics) AS intersectionSize,
             size(seedTopicIds + [topic IN topics WHERE NOT topic.topic_id IN seedTopicIds]) AS unionSize,
             seedTopicIds
        WHERE intersectionSize > 0

        WITH candidate, domain, collection, department, topics, sharedTopics, newTopics, intersectionSize,
             round(1000.0 * intersectionSize / unionSize) / 1000.0 AS jaccard_score,
             round(
               1000.0 * intersectionSize /
               sqrt(toFloat(size(seedTopicIds)) * toFloat(size(topics)))
             ) / 1000.0 AS cosine_score

        WITH candidate AS d, domain, collection, department, topics, sharedTopics, newTopics, intersectionSize,
             jaccard_score, cosine_score,
             round(
               1000.0 * (
                 jaccard_score * 0.65 +
                 cosine_score * 0.25 +
                 CASE WHEN size(newTopics) > 0 THEN 0.10 ELSE 0 END
               )
             ) / 1000.0 AS recommender_score

        OPTIONAL MATCH (p:Person {{person_id: $person_id}})
        OPTIONAL MATCH (p)-[direct:HAS_ACCESS]->(d)
        OPTIONAL MATCH (p)-[override:ACCESS_OVERRIDE]->(d)
        WITH d, domain, collection, department, topics, sharedTopics, newTopics, intersectionSize,
             jaccard_score, cosine_score, recommender_score, direct,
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
        WITH d, domain, collection, department, topics, sharedTopics, newTopics, intersectionSize,
             jaccard_score, cosine_score, recommender_score, direct, overrides,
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
        WITH d, domain, collection, department, topics, sharedTopics, newTopics, intersectionSize,
             jaccard_score, cosine_score, recommender_score, direct, overrides, org_policies,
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
               org_policies AS org_policies,
               intersectionSize AS shared_topic_count,
               jaccard_score AS jaccard_score,
               cosine_score AS cosine_score,
               recommender_score AS recommender_score,
               CASE
                 WHEN size(newTopics) > 0 THEN "Contexto ampliado"
                 ELSE "Relacionado directo"
               END AS recommendation_type,
               sharedTopics AS shared_topics,
               newTopics[0..5] AS differentiator_topics,
               size(newTopics) AS differentiator_topic_count
        ORDER BY recommender_score DESC,
                 jaccard_score DESC,
                 differentiator_topic_count DESC,
                 cosine_score DESC,
                 shared_topic_count DESC,
                 d.doc_id
        LIMIT {safe_limit}
        """

    def _graph_recommendation_params(
        self,
        *,
        seed_doc_ids: list[str],
        excluded_doc_ids: list[str],
        user: UserContext,
    ) -> dict[str, Any]:
        return {
            "seed_doc_ids": seed_doc_ids,
            "excluded_doc_ids": excluded_doc_ids,
            "person_id": user.person_id,
            "org_values": list(user.org_values()),
        }

    def _graph_recommendation_from_row(self, row: dict[str, Any]) -> GraphRecommendationCandidate:
        return GraphRecommendationCandidate(
            document=self._document_mapper.candidate_from_row(row),
            shared_topic_count=int(row.get("shared_topic_count") or 0),
            jaccard_score=float(row.get("jaccard_score") or 0.0),
            cosine_score=float(row.get("cosine_score") or 0.0),
            recommender_score=float(row.get("recommender_score") or 0.0),
            recommendation_type=row.get("recommendation_type") or "Relacionado directo",
            shared_topics=self._recommendation_topics_from_row(row.get("shared_topics", [])),
            differentiator_topics=self._recommendation_topics_from_row(row.get("differentiator_topics", [])),
        )

    def _recommendation_topics_from_row(self, rows: list[dict[str, Any]]) -> list[TopicRef]:
        return [
            TopicRef(
                topic_id=item["topic_id"],
                topic_name=item.get("topic_name"),
                topic_slug=item.get("topic_slug"),
            )
            for item in rows
            if item and item.get("topic_id")
        ]

    def _refresh_document_review_aggregates(self, session: Any, doc_id: str) -> None:
        session.run(
            """
            MATCH (d:Document {doc_id: $doc_id})
            OPTIONAL MATCH (d)<-[:REVIEWS]-(r:Review)
            WHERE r IS NULL OR coalesce(r.review_status, "active") = "active"
            WITH d, collect(r) AS reviews
            SET d.review_count = size(reviews),
                d.avg_rating = CASE WHEN size(reviews) = 0 THEN 0.0
                                    ELSE round(100.0 * reduce(total = 0.0, review IN reviews | total + toFloat(review.rating)) / size(reviews)) / 100.0
                               END
            """,
            doc_id=doc_id,
        )

    def _review_from_row(self, row: dict[str, Any]) -> ReviewDto:
        return ReviewDto(
            review_id=row["review_id"],
            doc_id=row["doc_id"],
            reviewer=ReviewAuthorDto(
                person_id=row.get("reviewer_person_id") or "",
                name=row.get("reviewer_name"),
            ),
            rating=float(row.get("rating") or 0.0),
            review_text=row.get("review_text") or "",
            reviewed_at=row.get("reviewed_at") or "",
            updated_at=row.get("updated_at"),
            review_source=row.get("review_source") or "human",
            review_status=row.get("review_status") or "active",
            helpful_count=int(row.get("helpful_count") or 0),
            not_helpful_count=int(row.get("not_helpful_count") or 0),
            review_score=int(row.get("review_score") or 0),
            current_user_vote=row.get("current_user_vote"),
            topics=[self._topic_from_row(item) for item in row.get("topics", []) if item],
        )

    def _topic_from_row(self, row: dict[str, Any]) -> ReviewTopicDto:
        return ReviewTopicDto(
            review_topic_id=row.get("review_topic_id") or "",
            topic_name=row.get("topic_name") or "",
            topic_slug=row.get("topic_slug"),
            topic_type=row.get("topic_type"),
            mention_count=int(row.get("mention_count") or 0),
        )

    def _summary_from_row(self, row: dict[str, Any] | None) -> ReviewSummaryDto:
        if not row:
            return ReviewSummaryDto(status="pending")
        return ReviewSummaryDto(
            summary_id=row.get("summary_id"),
            summary_text=row.get("summary_text"),
            generated_at=row.get("generated_at"),
            source=row.get("source"),
            status=row.get("status") or "pending",
            model_version=row.get("model_version"),
        )

    def _cursor_to_offset(self, cursor: str | None) -> int:
        if not cursor:
            return 0
        try:
            return max(0, int(cursor))
        except ValueError:
            return 0

    def _now(self) -> str:
        return datetime.now(timezone.utc).isoformat()
