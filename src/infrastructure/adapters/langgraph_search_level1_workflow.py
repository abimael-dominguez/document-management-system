"""LangGraph wrapper for the Search Level 1 search use case."""

from __future__ import annotations

from typing import Any
from uuid import uuid4

from src.application.dtos.search_request_dto import SearchRequestDto
from src.application.dtos.search_response_dto import SearchResponseDto
from src.application.interfaces.search_level1_workflow import SearchLevel1Workflow
from src.application.use_cases.run_search_level1_use_case import RunSearchLevel1UseCase
from src.infrastructure.persistence.langgraph_checkpointer import (
    CheckpointerResource,
    build_langgraph_checkpointer_resource,
)


class LangGraphSearchLevel1Workflow(SearchLevel1Workflow):
    """Run the application use case through LangGraph-owned checkpointing."""

    def __init__(
        self,
        *,
        use_case: RunSearchLevel1UseCase,
        postgres_dsn: str | None = None,
        postgres_pool_min_size: int = 1,
        postgres_pool_max_size: int = 5,
    ) -> None:
        self._use_case = use_case
        self._checkpointer_resource = build_langgraph_checkpointer_resource(
            postgres_dsn=postgres_dsn,
            postgres_pool_min_size=postgres_pool_min_size,
            postgres_pool_max_size=postgres_pool_max_size,
        )
        self._graph = self._build_graph(checkpointer_resource=self._checkpointer_resource)

    def run(self, *, request: SearchRequestDto) -> SearchResponseDto:
        """Execute the application use case inside a checkpointed graph when available."""

        request_with_thread = self._request_with_thread_id(request)
        if not self._graph:
            return self._use_case.run(request=request_with_thread)
        state = {"request": request_with_thread}
        config = {"configurable": {"thread_id": request_with_thread.thread_id}}
        result = self._graph.invoke(state, config=config)
        return result["response"]

    def close(self) -> None:
        """Release checkpointer resources owned by this wrapper."""

        self._checkpointer_resource.close()

    def _build_graph(self, *, checkpointer_resource: CheckpointerResource) -> Any | None:
        try:
            from langgraph.graph import END, START, StateGraph
            from typing_extensions import TypedDict
        except ImportError:
            return None

        class WorkflowState(TypedDict, total=False):
            request: SearchRequestDto
            response: SearchResponseDto

        workflow = StateGraph(WorkflowState)
        workflow.add_node("run_search_level1", self._run_use_case_node)
        workflow.add_edge(START, "run_search_level1")
        workflow.add_edge("run_search_level1", END)
        return workflow.compile(checkpointer=checkpointer_resource.checkpointer)

    def _run_use_case_node(self, state: dict[str, SearchRequestDto]) -> dict[str, SearchResponseDto]:
        return {"response": self._use_case.run(request=state["request"])}

    def _request_with_thread_id(self, request: SearchRequestDto) -> SearchRequestDto:
        if request.thread_id:
            return request
        return request.model_copy(update={"thread_id": f"thread_{uuid4().hex}"})
