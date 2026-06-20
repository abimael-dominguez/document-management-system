"""LangGraph graph builder for Search Level 2 orchestration."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from src.application.dtos.document_result_dto import DocumentResultDto
from src.application.dtos.search_debug_dto import SearchDebugQueryDto
from src.application.dtos.search_request_dto import SearchRequestDto
from src.application.dtos.search_response_dto import SearchResponseDto
from src.domain.entities.document_candidate import DocumentCandidate
from src.domain.entities.search_filters import SearchFilters
from src.domain.entities.user_context import UserContext
from src.infrastructure.persistence.langgraph_checkpointer import CheckpointerResource


@dataclass(frozen=True)
class SearchLevel2StepNames:
    """Stable node names exposed in SL2 debug traces."""

    run_level1_retrieval: str
    decide_hybrid_continuation: str
    build_semantic_filters: str
    embed_query: str
    semantic_search: str
    filter_semantic_candidates: str
    apply_semantic_abac: str
    merge_hybrid_results: str
    build_level2_response: str
    persist_level2_audit: str


@dataclass(frozen=True)
class SearchLevel2GraphNodes:
    """Callable node handlers used by the LangGraph builder."""

    run_level1_retrieval: Callable[[dict[str, Any]], dict[str, Any]]
    decide_hybrid_continuation: Callable[[dict[str, Any]], dict[str, Any]]
    build_semantic_filters: Callable[[dict[str, Any]], dict[str, Any]]
    embed_query: Callable[[dict[str, Any]], dict[str, Any]]
    semantic_search: Callable[[dict[str, Any]], dict[str, Any]]
    filter_semantic_candidates: Callable[[dict[str, Any]], dict[str, Any]]
    apply_semantic_abac: Callable[[dict[str, Any]], dict[str, Any]]
    merge_hybrid_results: Callable[[dict[str, Any]], dict[str, Any]]
    build_level2_response: Callable[[dict[str, Any]], dict[str, Any]]
    persist_level2_audit: Callable[[dict[str, Any]], dict[str, Any]]
    route_after_decision: Callable[[dict[str, Any]], str]
    route_after_embedding: Callable[[dict[str, Any]], str]
    route_after_semantic_search: Callable[[dict[str, Any]], str]


def build_search_level2_graph(
    *,
    checkpointer_resource: CheckpointerResource,
    step_names: SearchLevel2StepNames,
    nodes: SearchLevel2GraphNodes,
) -> Any | None:
    """Compile the SL2 LangGraph if the runtime dependency is installed."""

    try:
        from langgraph.graph import END, START, StateGraph
        from typing_extensions import TypedDict
    except ImportError:
        return None

    class WorkflowState(TypedDict, total=False):
        request: SearchRequestDto
        level1_response: SearchResponseDto
        trusted_user: UserContext
        filters: SearchFilters
        query_debugs: list[SearchDebugQueryDto]
        trace_steps: list[str]
        fallback_strategy: str
        semantic_error: str | None
        continue_hybrid: bool
        blocked_discovery_prompt: bool
        query_vector: list[float]
        semantic_query_used: bool
        semantic_candidates: list[DocumentCandidate]
        semantic_filter_debug: dict[str, Any]
        semantic_results: list[DocumentResultDto]
        merged_results: list[DocumentResultDto]
        blocked_count: int
        response: SearchResponseDto

    workflow = StateGraph(WorkflowState)
    workflow.add_node(step_names.run_level1_retrieval, nodes.run_level1_retrieval)
    workflow.add_node(step_names.decide_hybrid_continuation, nodes.decide_hybrid_continuation)
    workflow.add_node(step_names.build_semantic_filters, nodes.build_semantic_filters)
    workflow.add_node(step_names.embed_query, nodes.embed_query)
    workflow.add_node(step_names.semantic_search, nodes.semantic_search)
    workflow.add_node(step_names.filter_semantic_candidates, nodes.filter_semantic_candidates)
    workflow.add_node(step_names.apply_semantic_abac, nodes.apply_semantic_abac)
    workflow.add_node(step_names.merge_hybrid_results, nodes.merge_hybrid_results)
    workflow.add_node(step_names.build_level2_response, nodes.build_level2_response)
    workflow.add_node(step_names.persist_level2_audit, nodes.persist_level2_audit)

    workflow.add_edge(START, step_names.run_level1_retrieval)
    workflow.add_edge(step_names.run_level1_retrieval, step_names.decide_hybrid_continuation)
    workflow.add_conditional_edges(
        step_names.decide_hybrid_continuation,
        nodes.route_after_decision,
        {
            step_names.build_semantic_filters: step_names.build_semantic_filters,
            step_names.build_level2_response: step_names.build_level2_response,
        },
    )
    workflow.add_edge(step_names.build_semantic_filters, step_names.embed_query)
    workflow.add_conditional_edges(
        step_names.embed_query,
        nodes.route_after_embedding,
        {
            step_names.semantic_search: step_names.semantic_search,
            step_names.build_level2_response: step_names.build_level2_response,
        },
    )
    workflow.add_conditional_edges(
        step_names.semantic_search,
        nodes.route_after_semantic_search,
        {
            step_names.filter_semantic_candidates: step_names.filter_semantic_candidates,
            step_names.build_level2_response: step_names.build_level2_response,
        },
    )
    workflow.add_edge(step_names.filter_semantic_candidates, step_names.apply_semantic_abac)
    workflow.add_edge(step_names.apply_semantic_abac, step_names.merge_hybrid_results)
    workflow.add_edge(step_names.merge_hybrid_results, step_names.build_level2_response)
    workflow.add_edge(step_names.build_level2_response, step_names.persist_level2_audit)
    workflow.add_edge(step_names.persist_level2_audit, END)
    return workflow.compile(checkpointer=checkpointer_resource.checkpointer)
