"""Safe debug block builder for Search Level 2 responses."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from src.application.dtos.search_debug_dto import SearchDebugDto, SearchDebugQueryDto


@dataclass(frozen=True)
class SearchLevel2DebugBuilder:
    """Build SL2 debug metadata without exposing vectors or source text."""

    embedding_model: str
    embedding_dimensions: int
    semantic_min_score: float
    semantic_confident_score: float

    def build(
        self,
        *,
        base_debug: SearchDebugDto | None,
        query_debugs: list[SearchDebugQueryDto],
        fallback_strategy: str,
        semantic_error: str | None,
        trace_steps: list[str],
        retrieval_purpose: str = "interactive",
        result_reason: str | None = None,
        semantic_filter_debug: dict[str, Any] | None = None,
        semantic_query_used: bool = False,
    ) -> SearchDebugDto | None:
        """Return an L1-compatible debug object enriched with SL2 trace data.

        The debug block carries ``retrieval_purpose`` so SL3 runs can be traced
        as evidence retrieval, while still omitting vectors, query embeddings,
        source text, paths, and any protected document content.
        """

        if not base_debug:
            return None
        if not query_debugs:
            query_debugs = list(base_debug.attempted_queries)
        latest = query_debugs[-1] if query_debugs else base_debug.executed_query
        if latest:
            latest = self._with_level2_parameters(
                latest=latest,
                semantic_error=semantic_error,
                retrieval_purpose=retrieval_purpose,
                result_reason=result_reason,
                semantic_filter_debug=semantic_filter_debug,
                semantic_query_used=semantic_query_used,
                trace_steps=trace_steps,
            )
            if query_debugs:
                query_debugs[-1] = latest
        return base_debug.model_copy(
            update={
                "fallback_strategy": fallback_strategy,
                "retrieval_purpose": retrieval_purpose,
                "executed_query": latest,
                "attempted_queries": query_debugs,
                "trace_steps": trace_steps,
            }
        )

    def _with_level2_parameters(
        self,
        *,
        latest: SearchDebugQueryDto,
        semantic_error: str | None,
        retrieval_purpose: str,
        result_reason: str | None,
        semantic_filter_debug: dict[str, Any] | None,
        semantic_query_used: bool,
        trace_steps: list[str],
    ) -> SearchDebugQueryDto:
        parameters: dict[str, Any] = dict(latest.parameters)
        parameters["search_level2"] = {
            "embedding_model": self.embedding_model,
            "embedding_dimensions": self.embedding_dimensions,
            "semantic_min_score": self.semantic_min_score,
            "semantic_confident_score": self.semantic_confident_score,
            "retrieval_purpose": retrieval_purpose,
            "semantic_error": semantic_error,
            "result_reason": result_reason,
            "semantic_filter": semantic_filter_debug or {},
            "semantic_query_used": semantic_query_used,
            "trace_steps": trace_steps,
        }
        return latest.model_copy(update={"parameters": parameters})
