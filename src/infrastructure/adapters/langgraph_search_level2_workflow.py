"""LangGraph orchestration for Search Level 2 hybrid GraphRAG retrieval."""

from __future__ import annotations

from dataclasses import replace
from typing import Any
from uuid import uuid4

from src.application.dtos.document_result_dto import DocumentResultDto
from src.application.dtos.search_debug_dto import SearchDebugQueryDto
from src.application.dtos.search_request_dto import SearchRequestDto
from src.application.dtos.search_response_dto import SearchResponseDto
from src.application.interfaces.audit_logger import AuditLogger
from src.application.interfaces.document_repository import DocumentRepository
from src.application.interfaces.embedding_provider import EmbeddingProvider
from src.application.interfaces.search_level1_workflow import SearchLevel1Workflow
from src.application.interfaces.search_level2_semantic_repository import SearchLevel2SemanticRepository
from src.application.interfaces.search_level2_workflow import SearchLevel2Workflow
from src.application.mappers.document_result_mapper import DocumentResultMapper
from src.application.services.search_level2_filter_factory import SearchLevel2FilterFactory
from src.application.services.search_level2_result_merger import SearchLevel2ResultMerger
from src.domain.entities.document_candidate import DocumentCandidate
from src.domain.entities.search_filters import SearchFilters
from src.domain.entities.user_context import UserContext
from src.domain.services.access_policy_service import AccessPolicyService
from src.domain.services.intent_security_service import IntentSecurityService
from src.domain.services.text_relevance_policy import TextRelevancePolicy
from src.infrastructure.adapters.search_level2.langgraph_search_level2_graph import (
    SearchLevel2GraphNodes,
    SearchLevel2StepNames,
    build_search_level2_graph,
)
from src.infrastructure.adapters.search_level2.langgraph_search_level2_debug import SearchLevel2DebugBuilder
from src.infrastructure.persistence.langgraph_checkpointer import build_langgraph_checkpointer_resource


class LangGraphSearchLevel2Workflow(SearchLevel2Workflow):
    """Coordinate SL2 retrieval as explicit LangGraph stages with safe L1 fallback."""

    _TRACE_RUN_L1 = "run_level1_retrieval"
    _TRACE_DECIDE = "decide_hybrid_continuation"
    _TRACE_FILTERS = "build_semantic_filters"
    _TRACE_EMBED = "embed_query"
    _TRACE_SEMANTIC = "semantic_search"
    _TRACE_FILTER_CANDIDATES = "filter_semantic_candidates"
    _TRACE_ABAC = "apply_semantic_abac"
    _TRACE_MERGE = "merge_hybrid_results"
    _TRACE_RESPONSE = "build_level2_response"
    _TRACE_AUDIT = "persist_level2_audit"

    def __init__(
        self,
        *,
        search_level1_workflow: SearchLevel1Workflow,
        document_repository: DocumentRepository,
        semantic_repository: SearchLevel2SemanticRepository,
        embedding_provider: EmbeddingProvider,
        access_policy_service: AccessPolicyService,
        document_result_mapper: DocumentResultMapper,
        result_merger: SearchLevel2ResultMerger,
        filter_factory: SearchLevel2FilterFactory,
        audit_logger: AuditLogger,
        intent_security_service: IntentSecurityService,
        text_relevance_policy: TextRelevancePolicy,
        embedding_model: str = "text-embedding-3-large",
        embedding_dimensions: int = 1024,
        semantic_min_score: float = 0.68,
        semantic_confident_score: float = 0.72,
        postgres_dsn: str | None = None,
        postgres_pool_min_size: int = 1,
        postgres_pool_max_size: int = 5,
    ) -> None:
        self._search_level1_workflow = search_level1_workflow
        self._document_repository = document_repository
        self._semantic_repository = semantic_repository
        self._embedding_provider = embedding_provider
        self._access_policy_service = access_policy_service
        self._document_result_mapper = document_result_mapper
        self._result_merger = result_merger
        self._filter_factory = filter_factory
        self._audit_logger = audit_logger
        self._intent_security_service = intent_security_service
        self._text_relevance_policy = text_relevance_policy
        self._embedding_model = embedding_model
        self._embedding_dimensions = embedding_dimensions
        self._semantic_min_score = semantic_min_score
        self._semantic_confident_score = max(semantic_min_score, semantic_confident_score)
        self._debug_builder = SearchLevel2DebugBuilder(
            embedding_model=embedding_model,
            embedding_dimensions=embedding_dimensions,
            semantic_min_score=semantic_min_score,
            semantic_confident_score=self._semantic_confident_score,
        )
        self._checkpointer_resource = build_langgraph_checkpointer_resource(
            postgres_dsn=postgres_dsn,
            postgres_pool_min_size=postgres_pool_min_size,
            postgres_pool_max_size=postgres_pool_max_size,
        )
        self._step_names = SearchLevel2StepNames(
            run_level1_retrieval=self._TRACE_RUN_L1,
            decide_hybrid_continuation=self._TRACE_DECIDE,
            build_semantic_filters=self._TRACE_FILTERS,
            embed_query=self._TRACE_EMBED,
            semantic_search=self._TRACE_SEMANTIC,
            filter_semantic_candidates=self._TRACE_FILTER_CANDIDATES,
            apply_semantic_abac=self._TRACE_ABAC,
            merge_hybrid_results=self._TRACE_MERGE,
            build_level2_response=self._TRACE_RESPONSE,
            persist_level2_audit=self._TRACE_AUDIT,
        )
        self._graph = build_search_level2_graph(
            checkpointer_resource=self._checkpointer_resource,
            step_names=self._step_names,
            nodes=SearchLevel2GraphNodes(
                run_level1_retrieval=self._run_level1_retrieval_node,
                decide_hybrid_continuation=self._decide_hybrid_continuation_node,
                build_semantic_filters=self._build_semantic_filters_node,
                embed_query=self._embed_query_node,
                semantic_search=self._semantic_search_node,
                filter_semantic_candidates=self._filter_semantic_candidates_node,
                apply_semantic_abac=self._apply_semantic_abac_node,
                merge_hybrid_results=self._merge_hybrid_results_node,
                build_level2_response=self._build_level2_response_node,
                persist_level2_audit=self._persist_level2_audit_node,
                route_after_decision=self._route_after_decision,
                route_after_embedding=self._route_after_embedding,
                route_after_semantic_search=self._route_after_semantic_search,
            ),
        )

    def run(self, *, request: SearchRequestDto) -> SearchResponseDto:
        """Run Search Level 2 and return a response compatible with Level 1."""

        request_with_thread = self._request_with_thread_id(request)
        initial_state: dict[str, Any] = {
            "request": request_with_thread,
            "trace_steps": [],
            "fallback_strategy": "hybrid_graph_semantic",
            "semantic_error": None,
            "query_debugs": [],
            "continue_hybrid": False,
            "blocked_discovery_prompt": False,
            "semantic_candidates": [],
            "semantic_results": [],
            "merged_results": [],
            "blocked_count": 0,
        }
        if not self._graph:
            state = self._run_without_langgraph(initial_state)
        else:
            config = {"configurable": {"thread_id": request_with_thread.thread_id}}
            state = self._graph.invoke(initial_state, config=config)
        return state["response"]

    def close(self) -> None:
        """Release checkpoint resources owned by SL2."""

        self._checkpointer_resource.close()

    def _run_without_langgraph(self, state: dict[str, Any]) -> dict[str, Any]:
        state.update(self._run_level1_retrieval_node(state))
        state.update(self._decide_hybrid_continuation_node(state))
        if state.get("continue_hybrid"):
            state.update(self._build_semantic_filters_node(state))
            state.update(self._embed_query_node(state))
            if state.get("fallback_strategy") == "hybrid_graph_semantic":
                state.update(self._semantic_search_node(state))
            if state.get("fallback_strategy") in {"hybrid_graph_semantic", "level2_semantic_no_candidates"}:
                state.update(self._filter_semantic_candidates_node(state))
                state.update(self._apply_semantic_abac_node(state))
                state.update(self._merge_hybrid_results_node(state))
        state.update(self._build_level2_response_node(state))
        state.update(self._persist_level2_audit_node(state))
        return state

    def _run_level1_retrieval_node(self, state: dict[str, Any]) -> dict[str, Any]:
        request = state["request"]
        level1_request = request.model_copy(update={"thread_id": f"{request.thread_id}:level1"})
        response = self._search_level1_workflow.run(request=level1_request)
        response = response.model_copy(update={"thread_id": request.thread_id})
        return {
            "level1_response": response,
            "query_debugs": list(response.debug.attempted_queries) if response.debug else [],
            "trace_steps": self._append_trace(state, self._TRACE_RUN_L1),
        }

    def _decide_hybrid_continuation_node(self, state: dict[str, Any]) -> dict[str, Any]:
        response: SearchResponseDto = state["level1_response"]
        continue_hybrid = response.answer_type == "documents" and response.interpreted_intent.intent == "document_search"
        update: dict[str, Any] = {
            "continue_hybrid": continue_hybrid,
            "trace_steps": self._append_trace(state, self._TRACE_DECIDE),
        }
        if not continue_hybrid:
            update["fallback_strategy"] = "delegated_to_level1"
            return update

        request = state["request"]
        trusted_user = self._document_repository.get_user_context(person_id=request.user.person_id)
        if not trusted_user:
            raise PermissionError("Unknown or inactive Bindex user.")
        update["trusted_user"] = trusted_user
        update["blocked_discovery_prompt"] = self._is_blocked_discovery_prompt(request.prompt)
        return update

    def _build_semantic_filters_node(self, state: dict[str, Any]) -> dict[str, Any]:
        request = state["request"]
        return {
            "filters": self._filter_factory.from_level1_response(
                response=state["level1_response"],
                explicit_filters=request.filters,
            ),
            "trace_steps": self._append_trace(state, self._TRACE_FILTERS),
        }

    def _embed_query_node(self, state: dict[str, Any]) -> dict[str, Any]:
        request = state["request"]
        embedding_text = request.semantic_query or request.prompt
        try:
            query_vector = self._embedding_provider.embed_text(
                text=embedding_text,
                model=self._embedding_model,
                dimensions=self._embedding_dimensions,
            )
        except Exception as exc:  # pragma: no cover - provider-specific exceptions stay adapter-owned.
            return {
                "semantic_error": exc.__class__.__name__,
                "fallback_strategy": "level2_embedding_unavailable",
                "trace_steps": self._append_trace(state, self._TRACE_EMBED),
            }
        return {
            "query_vector": query_vector,
            "semantic_query_used": bool(request.semantic_query),
            "trace_steps": self._append_trace(state, self._TRACE_EMBED),
        }

    def _semantic_search_node(self, state: dict[str, Any]) -> dict[str, Any]:
        request = state["request"]
        filters = state["filters"]
        trusted_user = state["trusted_user"]
        query_debugs = list(state.get("query_debugs") or [])
        query_debugs.append(
            self._semantic_repository.describe_semantic_search_query(
                filters=filters,
                user=trusted_user,
                limit=request.limit,
                dimensions=self._embedding_dimensions,
            )
        )
        try:
            candidates = self._semantic_repository.search_semantic_candidates(
                query_vector=state["query_vector"],
                filters=filters,
                user=trusted_user,
                limit=max(request.limit * 2, request.limit),
            )
        except Exception as exc:  # pragma: no cover - driver-specific exceptions stay adapter-owned.
            return {
                "query_debugs": query_debugs,
                "semantic_error": exc.__class__.__name__,
                "fallback_strategy": "level2_semantic_unavailable",
                "trace_steps": self._append_trace(state, self._TRACE_SEMANTIC),
            }
        return {
            "query_debugs": query_debugs,
            "semantic_candidates": candidates,
            "trace_steps": self._append_trace(state, self._TRACE_SEMANTIC),
        }

    def _filter_semantic_candidates_node(self, state: dict[str, Any]) -> dict[str, Any]:
        candidates: list[DocumentCandidate] = []
        dropped_low_confidence = 0
        filters = state["filters"]
        for candidate in state.get("semantic_candidates", []):
            filtered_candidate = self._semantic_candidate_with_text_relevance(
                candidate=candidate,
                filters=filters,
            )
            if filtered_candidate is None:
                dropped_low_confidence += 1
            else:
                candidates.append(filtered_candidate)
        update = {
            "semantic_candidates": candidates,
            "semantic_filter_debug": {
                "candidate_count_before": len(state.get("semantic_candidates", [])),
                "candidate_count_after": len(candidates),
                "dropped_low_confidence": dropped_low_confidence,
                "semantic_min_score": self._semantic_min_score,
                "semantic_confident_score": self._semantic_confident_score,
            },
            "trace_steps": self._append_trace(state, self._TRACE_FILTER_CANDIDATES),
        }
        if not candidates:
            update["fallback_strategy"] = "level2_semantic_no_candidates"
        return update

    def _apply_semantic_abac_node(self, state: dict[str, Any]) -> dict[str, Any]:
        trusted_user = state["trusted_user"]
        blocked_discovery_prompt = bool(state.get("blocked_discovery_prompt"))
        access_resolved: list[DocumentCandidate] = []
        blocked_count = 0
        for candidate in state.get("semantic_candidates", []):
            decision = self._access_policy_service.resolve(trusted_user, candidate.access_facts)
            candidate_with_decision = replace(candidate, access_decision=decision)
            if decision.allowed:
                access_resolved.append(candidate_with_decision)
            else:
                blocked_count += 1
                access_resolved.append(candidate_with_decision)

        if blocked_discovery_prompt:
            access_resolved = [
                candidate
                for candidate in access_resolved
                if candidate.access_decision and not candidate.access_decision.allowed
            ]
        semantic_results = [
            self._document_result_mapper.to_result(candidate)
            for candidate in access_resolved
        ]
        if not semantic_results and state.get("fallback_strategy") == "hybrid_graph_semantic":
            fallback_strategy = "level2_semantic_no_candidates"
        else:
            fallback_strategy = state.get("fallback_strategy", "hybrid_graph_semantic")
        return {
            "semantic_results": semantic_results,
            "semantic_blocked_count": blocked_count,
            "fallback_strategy": fallback_strategy,
            "trace_steps": self._append_trace(state, self._TRACE_ABAC),
        }

    def _merge_hybrid_results_node(self, state: dict[str, Any]) -> dict[str, Any]:
        level1_response: SearchResponseDto = state["level1_response"]
        request = state["request"]
        blocked_discovery_prompt = bool(state.get("blocked_discovery_prompt"))
        graph_results = [
            result
            for result in level1_response.results
            if not blocked_discovery_prompt or result.is_redacted
        ]
        merged_results = self._result_merger.merge(
            graph_results=graph_results,
            semantic_results=state.get("semantic_results", []),
            limit=request.limit,
        )
        return {
            "merged_results": merged_results,
            "blocked_count": sum(1 for result in merged_results if result.is_redacted),
            "trace_steps": self._append_trace(state, self._TRACE_MERGE),
        }

    def _build_level2_response_node(self, state: dict[str, Any]) -> dict[str, Any]:
        level1_response: SearchResponseDto = state["level1_response"]
        fallback_strategy = state.get("fallback_strategy", "hybrid_graph_semantic")
        if not state.get("continue_hybrid"):
            merged_results = level1_response.results
            blocked_count = level1_response.blocked_by_policy_count
        else:
            merged_results = state.get("merged_results") or level1_response.results
            blocked_count = (
                state.get("blocked_count")
                if "blocked_count" in state and state.get("merged_results")
                else sum(1 for result in merged_results if result.is_redacted)
            )
        if state.get("blocked_discovery_prompt") and not state.get("merged_results"):
            merged_results = [result for result in level1_response.results if result.is_redacted]
            blocked_count = sum(1 for result in merged_results if result.is_redacted)
        trace_steps = self._append_trace(state, self._TRACE_RESPONSE)
        result_reason = self._result_reason(
            continue_hybrid=bool(state.get("continue_hybrid")),
            fallback_strategy=fallback_strategy,
            merged_results=merged_results,
        )
        debug = self._debug_builder.build(
            base_debug=level1_response.debug,
            query_debugs=list(state.get("query_debugs") or []),
            fallback_strategy=fallback_strategy,
            semantic_error=state.get("semantic_error"),
            retrieval_purpose=state["request"].retrieval_purpose,
            result_reason=result_reason,
            trace_steps=trace_steps,
            semantic_filter_debug=state.get("semantic_filter_debug"),
            semantic_query_used=bool(state.get("semantic_query_used")),
        )
        return {
            "response": level1_response.model_copy(
                update={
                    "results": merged_results,
                    "fallback_strategy": fallback_strategy,
                    "blocked_by_policy_count": blocked_count,
                    "debug": debug,
                    "audit_id": level1_response.audit_id,
                }
            ),
            "trace_steps": trace_steps,
            "blocked_count": blocked_count,
        }

    def _persist_level2_audit_node(self, state: dict[str, Any]) -> dict[str, Any]:
        response: SearchResponseDto = state["response"]
        request: SearchRequestDto = state["request"]
        trace_steps = self._append_trace(state, self._TRACE_AUDIT)
        audit_id = self._audit_logger.record_event(
            event_type="search_level2_completed",
            payload={
                "thread_id": response.thread_id,
                "person_id": request.user.person_id,
                "prompt": request.prompt,
                "retrieval_purpose": request.retrieval_purpose,
                "returned_doc_ids": [result.doc_id for result in response.results],
                "redacted_doc_ids": [result.doc_id for result in response.results if result.is_redacted],
                "fallback_strategy": response.fallback_strategy,
                "embedding_model": self._embedding_model,
                "embedding_dimensions": self._embedding_dimensions,
                "semantic_error": state.get("semantic_error"),
                "trace_steps": trace_steps,
            },
        )
        debug = response.debug.model_copy(update={"trace_steps": trace_steps}) if response.debug else None
        return {
            "response": response.model_copy(update={"audit_id": audit_id, "debug": debug}),
            "trace_steps": trace_steps,
        }

    def _route_after_decision(self, state: dict[str, Any]) -> str:
        return self._TRACE_FILTERS if state.get("continue_hybrid") else self._TRACE_RESPONSE

    def _route_after_embedding(self, state: dict[str, Any]) -> str:
        return self._TRACE_RESPONSE if state.get("fallback_strategy") == "level2_embedding_unavailable" else self._TRACE_SEMANTIC

    def _route_after_semantic_search(self, state: dict[str, Any]) -> str:
        return self._TRACE_RESPONSE if state.get("fallback_strategy") == "level2_semantic_unavailable" else self._TRACE_FILTER_CANDIDATES

    def _is_blocked_discovery_prompt(self, prompt: str) -> bool:
        return self._intent_security_service.classify_prompt(prompt).decision == "ALLOW_REDACTED"

    def _semantic_candidate_with_text_relevance(
        self,
        *,
        candidate: DocumentCandidate,
        filters: SearchFilters,
    ) -> DocumentCandidate | None:
        semantic_score = candidate.semantic_score
        if semantic_score is None:
            return candidate
        if semantic_score < self._semantic_min_score:
            return None

        coverage = self._safe_text_coverage(candidate=candidate, filters=filters)
        if coverage is None:
            return candidate

        matched_count, required_terms, coverage_ratio, minimum_coverage = coverage
        candidate_with_coverage = replace(
            candidate,
            query_match_score=max(candidate.query_match_score or 0.0, round(coverage_ratio, 4)),
        )
        if semantic_score >= self._semantic_confident_score:
            return candidate_with_coverage
        if matched_count >= required_terms and coverage_ratio >= minimum_coverage:
            return candidate_with_coverage
        return None

    def _safe_text_coverage(
        self,
        *,
        candidate: DocumentCandidate,
        filters: SearchFilters,
    ) -> tuple[int, int, float, float] | None:
        effective_terms = self._text_relevance_policy.effective_terms(filters.free_text)
        if not effective_terms:
            return None
        text_scope = self._text_relevance_policy.candidate_text_scope(candidate)
        matched_count = sum(
            1
            for term in effective_terms
            if any(variant in text_scope for variant in [term, *self._text_relevance_policy.singular_terms(term)])
        )
        required_terms, minimum_coverage = self._text_relevance_policy.coverage_policy(len(effective_terms))
        coverage_ratio = matched_count / len(effective_terms)
        return matched_count, required_terms, coverage_ratio, minimum_coverage

    def _result_reason(
        self,
        *,
        continue_hybrid: bool,
        fallback_strategy: str,
        merged_results: list[DocumentResultDto],
    ) -> str | None:
        if (
            continue_hybrid
            and fallback_strategy == "level2_semantic_no_candidates"
            and not merged_results
        ):
            return "semantic_relevance_below_threshold"
        return None

    def _append_trace(self, state: dict[str, Any], step: str) -> list[str]:
        return [*state.get("trace_steps", []), step]

    def _request_with_thread_id(self, request: SearchRequestDto) -> SearchRequestDto:
        if request.thread_id:
            return request
        return request.model_copy(update={"thread_id": f"thread_{uuid4().hex}"})
