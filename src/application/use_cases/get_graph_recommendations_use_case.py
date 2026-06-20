"""Use case for deterministic graph recommendations."""

from __future__ import annotations

from dataclasses import replace

from src.application.dtos.auth_context_dto import AuthContextDto
from src.application.dtos.graph_recommendation_dto import (
    GraphRecommendationDebugDto,
    GraphRecommendationDto,
    GraphRecommendationRequestDto,
    GraphRecommendationResponseDto,
)
from src.application.interfaces.document_repository import DocumentRepository
from src.application.interfaces.graph_recommendation_repository import GraphRecommendationRepository
from src.application.mappers.document_result_mapper import DocumentResultMapper
from src.domain.services.access_policy_service import AccessPolicyService


class GetGraphRecommendationsUseCase:
    """Return authorized recommendations near the current Search Level 1 context."""

    def __init__(
        self,
        *,
        document_repository: DocumentRepository,
        graph_recommendation_repository: GraphRecommendationRepository,
        access_policy_service: AccessPolicyService,
        document_result_mapper: DocumentResultMapper,
        debug_responses_enabled: bool = False,
    ) -> None:
        self._document_repository = document_repository
        self._graph_recommendation_repository = graph_recommendation_repository
        self._access_policy_service = access_policy_service
        self._document_result_mapper = document_result_mapper
        self._debug_responses_enabled = debug_responses_enabled

    def run(
        self,
        *,
        request: GraphRecommendationRequestDto,
        user: AuthContextDto,
    ) -> GraphRecommendationResponseDto:
        """Return recommendations using only authorized seeds and candidates."""

        trusted_user = self._document_repository.get_user_context(person_id=user.person_id)
        if not trusted_user:
            raise PermissionError("Unknown or inactive Bindex user.")

        seed_doc_ids = self._authorized_seed_doc_ids(
            requested_doc_ids=self._dedupe(request.seed_doc_ids),
            user=trusted_user,
        )[:3]
        excluded_doc_ids = self._dedupe(request.excluded_doc_ids)
        if not seed_doc_ids:
            return GraphRecommendationResponseDto(
                debug=self._debug_block(
                    request=request,
                    seed_doc_ids=seed_doc_ids,
                    excluded_doc_ids=excluded_doc_ids,
                    user=trusted_user,
                ),
            )

        # Fetch extra rows before ABAC filtering so the UI can still receive up to request.limit items.
        retrieval_limit = min(max(request.limit * 3, request.limit), 50)
        candidates = self._graph_recommendation_repository.list_graph_recommendation_candidates(
            seed_doc_ids=seed_doc_ids,
            excluded_doc_ids=excluded_doc_ids,
            user=trusted_user,
            limit=retrieval_limit,
        )

        recommendations: list[GraphRecommendationDto] = []
        blocked_by_policy_count = 0
        excluded_doc_id_set = set(excluded_doc_ids)
        for candidate in candidates:
            if candidate.document.doc_id in excluded_doc_id_set:
                continue

            decision = self._access_policy_service.resolve(trusted_user, candidate.document.access_facts)
            if not decision.allowed:
                blocked_by_policy_count += 1
                continue

            if len(recommendations) < request.limit:
                document = self._document_result_mapper.to_result(
                    replace(candidate.document, access_decision=decision),
                )
                recommendations.append(
                    GraphRecommendationDto(
                        document=document,
                        shared_topic_count=candidate.shared_topic_count,
                        jaccard_score=candidate.jaccard_score,
                        cosine_score=candidate.cosine_score,
                        recommender_score=candidate.recommender_score,
                        recommendation_type=candidate.recommendation_type,
                        shared_topics=[self._topic_to_dict(topic) for topic in candidate.shared_topics],
                        differentiator_topics=[self._topic_to_dict(topic) for topic in candidate.differentiator_topics],
                    )
                )

        return GraphRecommendationResponseDto(
            recommendations=recommendations,
            blocked_by_policy_count=blocked_by_policy_count,
            debug=self._debug_block(
                request=request,
                seed_doc_ids=seed_doc_ids,
                excluded_doc_ids=excluded_doc_ids,
                user=trusted_user,
            ),
        )

    def _debug_block(
        self,
        *,
        request: GraphRecommendationRequestDto,
        seed_doc_ids: list[str],
        excluded_doc_ids: list[str],
        user,
    ) -> GraphRecommendationDebugDto | None:
        if not request.debug or not self._debug_responses_enabled:
            return None
        return GraphRecommendationDebugDto(
            executed_query=self._graph_recommendation_repository.describe_graph_recommendation_query(
                seed_doc_ids=seed_doc_ids,
                excluded_doc_ids=excluded_doc_ids,
                user=user,
                limit=request.limit,
            )
        )

    def _dedupe(self, values: list[str]) -> list[str]:
        deduped: list[str] = []
        for value in values:
            normalized = value.strip()
            if normalized and normalized not in deduped:
                deduped.append(normalized)
        return deduped

    def _authorized_seed_doc_ids(self, *, requested_doc_ids: list[str], user) -> list[str]:
        authorized = []
        for doc_id in requested_doc_ids:
            document = self._document_repository.get_document(doc_id=doc_id, user=user)
            if not document:
                continue
            decision = self._access_policy_service.resolve(user, document.access_facts)
            if decision.allowed:
                authorized.append(doc_id)
        return authorized

    def _topic_to_dict(self, topic) -> dict[str, str | None]:
        return {
            "topic_id": topic.topic_id,
            "topic_name": topic.topic_name,
            "topic_slug": topic.topic_slug,
        }
