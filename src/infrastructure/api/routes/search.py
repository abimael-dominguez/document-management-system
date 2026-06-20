"""Search routes for Bindex GraphRAG search levels."""

from __future__ import annotations

import json
import unicodedata
from typing import Annotated, Literal

from fastapi import APIRouter, Header, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, field_validator

from src.application.dtos.auth_context_dto import AuthContextDto
from src.application.dtos.catalog_context_dto import CatalogContextDto
from src.application.dtos.graph_recommendation_dto import GraphRecommendationRequestDto
from src.application.dtos.search_capability_plan_dto import SearchCapabilityFiltersDto
from src.application.dtos.search_level3_dto import (
    SearchLevel3Mode,
    SearchLevel3RequestDto,
    normalize_search_level3_mode,
)
from src.application.dtos.search_request_dto import SearchRequestDto
from src.application.dtos.search_response_dto import SearchResponseDto
from src.application.exceptions.model_not_allowed import ModelNotAllowedError
from src.domain.exceptions.invalid_intent import InvalidIntentError
from src.infrastructure.api.error_codes import (
    INVALID_REQUEST,
    MISSING_IDENTITY,
    MODEL_NOT_ALLOWED,
    UNKNOWN_USER,
)


class SearchBody(BaseModel):
    """HTTP body for deterministic Search Level 1 graph search, including explicit filter chips."""

    prompt: str = Field(min_length=1, max_length=6000)
    thread_id: str | None = None
    limit: int = Field(default=10, ge=1, le=50)
    model: str | None = Field(default=None, min_length=1, max_length=100)
    debug: bool = False
    context_doc_ids: list[str] = Field(default_factory=list, max_length=50)
    filters: SearchCapabilityFiltersDto | None = None
    filter_mode: Literal["merge", "replace"] = "merge"


class SearchLevel3Body(SearchBody):
    """HTTP body for consultative Search Level 3 synthesis."""

    synthesis_mode: SearchLevel3Mode = "po_discovery"
    include_reviews: bool = True

    @field_validator("synthesis_mode", mode="before")
    @classmethod
    def _normalize_synthesis_mode(cls, value: object) -> object:
        return normalize_search_level3_mode(value)


AutocompleteKind = Literal[
    "domain",
    "topic",
    "collection",
    "sensitivity",
    "compliance",
    "source",
    "file_type",
    "lifecycle",
    "tag",
    "document",
]


class AutocompleteSuggestionDto(BaseModel):
    """Safe autocomplete suggestion for catalog values or authorized documents."""

    kind: AutocompleteKind
    label: str
    value: str
    filter_field: str | None = None
    doc_id: str | None = None
    access: str | None = None


class AutocompleteDebugDto(BaseModel):
    """Debug/audit summary for autocomplete."""

    catalog_suggestions: int
    document_suggestions: int
    document_search_audit_id: str | None = None


class AutocompleteResponseDto(BaseModel):
    """Autocomplete suggestions plus auditable request metadata."""

    query: str
    suggestions: list[AutocompleteSuggestionDto] = Field(default_factory=list)
    audit_id: str
    debug: AutocompleteDebugDto


def build_router() -> APIRouter:
    """Create search routes for deterministic and future hybrid search levels."""

    router = APIRouter(prefix="/search", tags=["search"])

    @router.get("/context")
    def context(request: Request):
        return request.app.state.container.get_search_context.run()

    @router.get("/models")
    def models(request: Request):
        return request.app.state.container.model_config

    @router.get("/autocomplete")
    def autocomplete(
        request: Request,
        q: Annotated[str, Query(min_length=1, max_length=120)],
        x_bindex_person_id: Annotated[str | None, Header()] = None,
    ) -> AutocompleteResponseDto:
        """Return catalog suggestions and up to 5 ABAC-authorized document titles."""

        if not x_bindex_person_id:
            raise HTTPException(status_code=401, detail=MISSING_IDENTITY)

        query = q.strip()
        if not query:
            raise HTTPException(status_code=400, detail=INVALID_REQUEST)

        catalog = request.app.state.container.get_search_context.run()
        catalog_suggestions = _catalog_autocomplete_suggestions(catalog=catalog, query=query, limit=8)
        document_response = _document_autocomplete_response(
            request=request,
            query=query,
            person_id=x_bindex_person_id,
        )
        document_suggestions = _document_autocomplete_suggestions(document_response)
        suggestions = _dedupe_autocomplete_suggestions([*catalog_suggestions, *document_suggestions])[:12]
        audit_id = request.app.state.container.audit_logger.record_event(
            event_type="search_autocomplete_completed",
            payload={
                "person_id": x_bindex_person_id,
                "query": query,
                "suggestion_count": len(suggestions),
                "catalog_suggestions": len(catalog_suggestions),
                "document_suggestions": len(document_suggestions),
                "document_search_audit_id": document_response.audit_id if document_response else None,
                "security": [
                    "X-Bindex-Person-Id required.",
                    "Document suggestions are produced by Search Level 1 ABAC.",
                    "Redacted or blocked documents are excluded.",
                    "No snippets, paths or document URLs are returned.",
                ],
            },
        )

        return AutocompleteResponseDto(
            query=query,
            suggestions=suggestions,
            audit_id=audit_id,
            debug=AutocompleteDebugDto(
                catalog_suggestions=len(catalog_suggestions),
                document_suggestions=len(document_suggestions),
                document_search_audit_id=document_response.audit_id if document_response else None,
            ),
        )

    @router.post("/phase-1", include_in_schema=False)
    @router.post("/level-1")
    def search_level_1(
        body: SearchBody,
        request: Request,
        x_bindex_person_id: Annotated[str | None, Header()] = None,
    ):
        """Run deterministic search with backend-controlled retrieval and ABAC."""

        if not x_bindex_person_id:
            raise HTTPException(status_code=401, detail=MISSING_IDENTITY)
        search_request = SearchRequestDto(
            prompt=body.prompt,
            thread_id=body.thread_id,
            limit=body.limit,
            model=body.model,
            debug=body.debug,
            context_doc_ids=body.context_doc_ids,
            filters=body.filters,
            filter_mode=body.filter_mode,
            user=AuthContextDto(person_id=x_bindex_person_id),
        )
        try:
            return request.app.state.container.run_search_level1.run(request=search_request)
        except PermissionError as exc:
            raise HTTPException(status_code=401, detail=UNKNOWN_USER) from exc
        except InvalidIntentError as exc:
            raise HTTPException(status_code=400, detail=exc.to_api_detail()) from exc
        except ModelNotAllowedError as exc:
            raise HTTPException(status_code=400, detail=MODEL_NOT_ALLOWED) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=INVALID_REQUEST) from exc

    @router.post("/recommendations/graph")
    def graph_recommendations(
        body: GraphRecommendationRequestDto,
        request: Request,
        x_bindex_person_id: Annotated[str | None, Header()] = None,
    ):
        """Return deterministic graph-neighborhood recommendations for current results."""

        if not x_bindex_person_id:
            raise HTTPException(status_code=401, detail=MISSING_IDENTITY)
        try:
            return request.app.state.container.get_graph_recommendations.run(
                request=body,
                user=AuthContextDto(person_id=x_bindex_person_id),
            )
        except PermissionError as exc:
            raise HTTPException(status_code=401, detail=UNKNOWN_USER) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=INVALID_REQUEST) from exc

    @router.post("/phase-2", include_in_schema=False)
    @router.post("/level-2")
    def search_level_2(
        body: SearchBody,
        request: Request,
        x_bindex_person_id: Annotated[str | None, Header()] = None,
    ):
        """Run hybrid Search Level 2 with embeddings, graph retrieval, and ABAC."""

        if not x_bindex_person_id:
            raise HTTPException(status_code=401, detail=MISSING_IDENTITY)
        search_request = SearchRequestDto(
            prompt=body.prompt,
            thread_id=body.thread_id,
            limit=body.limit,
            model=body.model,
            debug=body.debug,
            context_doc_ids=body.context_doc_ids,
            filters=body.filters,
            filter_mode=body.filter_mode,
            user=AuthContextDto(person_id=x_bindex_person_id),
        )
        try:
            return request.app.state.container.run_search_level2.run(request=search_request)
        except PermissionError as exc:
            raise HTTPException(status_code=401, detail=UNKNOWN_USER) from exc
        except InvalidIntentError as exc:
            raise HTTPException(status_code=400, detail=exc.to_api_detail()) from exc
        except ModelNotAllowedError as exc:
            raise HTTPException(status_code=400, detail=MODEL_NOT_ALLOWED) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=INVALID_REQUEST) from exc

    @router.post("/phase-3", include_in_schema=False)
    @router.post("/level-3")
    def search_level_3(
        body: SearchLevel3Body,
        request: Request,
        x_bindex_person_id: Annotated[str | None, Header()] = None,
    ):
        """Run consultative synthesis from safe SL2 evidence and reviews."""

        if not x_bindex_person_id:
            raise HTTPException(status_code=401, detail=MISSING_IDENTITY)
        search_request = _search_level3_request_from_body(
            body=body,
            person_id=x_bindex_person_id,
        )
        try:
            return request.app.state.container.run_search_level3.run(request=search_request)
        except PermissionError as exc:
            raise HTTPException(status_code=401, detail=UNKNOWN_USER) from exc
        except InvalidIntentError as exc:
            raise HTTPException(status_code=400, detail=exc.to_api_detail()) from exc
        except ModelNotAllowedError as exc:
            raise HTTPException(status_code=400, detail=MODEL_NOT_ALLOWED) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=INVALID_REQUEST) from exc

    @router.post("/level-3/stream")
    def search_level_3_stream(
        body: SearchLevel3Body,
        request: Request,
        x_bindex_person_id: Annotated[str | None, Header()] = None,
    ):
        """Stream SL3 synthesis status and memo chunks after safe evidence is built."""

        if not x_bindex_person_id:
            raise HTTPException(status_code=401, detail=MISSING_IDENTITY)
        search_request = _search_level3_request_from_body(
            body=body,
            person_id=x_bindex_person_id,
        )

        def event_stream():
            try:
                for event in request.app.state.container.run_search_level3.stream(
                    request=search_request,
                ):
                    yield _sse_event(
                        event=event["event"],
                        data=event["data"],
                    )
            except PermissionError:
                yield _sse_event("error", {"detail": UNKNOWN_USER, "status": 401})
            except InvalidIntentError as exc:
                yield _sse_event("error", {"detail": exc.to_api_detail(), "status": 400})
            except ModelNotAllowedError:
                yield _sse_event("error", {"detail": MODEL_NOT_ALLOWED, "status": 400})
            except ValueError:
                yield _sse_event("error", {"detail": INVALID_REQUEST, "status": 400})
            except Exception:
                yield _sse_event("error", {"detail": "stream_generation_failed", "status": 502})

        return StreamingResponse(
            event_stream(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "X-Accel-Buffering": "no",
            },
        )

    return router


def _search_level3_request_from_body(
    *,
    body: SearchLevel3Body,
    person_id: str,
) -> SearchLevel3RequestDto:
    return SearchLevel3RequestDto(
        prompt=body.prompt,
        thread_id=body.thread_id,
        limit=body.limit,
        model=body.model,
        debug=body.debug,
        context_doc_ids=body.context_doc_ids,
        filters=body.filters,
        filter_mode=body.filter_mode,
        synthesis_mode=body.synthesis_mode,
        include_reviews=body.include_reviews,
        user=AuthContextDto(person_id=person_id),
    )


def _sse_event(event: str, data: dict) -> str:
    payload = json.dumps(data, ensure_ascii=False)
    return f"event: {event}\ndata: {payload}\n\n"


def _catalog_autocomplete_suggestions(
    *,
    catalog: CatalogContextDto,
    query: str,
    limit: int,
) -> list[AutocompleteSuggestionDto]:
    candidates: list[AutocompleteSuggestionDto] = []
    for domain in catalog.domains:
        candidates.append(
            AutocompleteSuggestionDto(
                kind="domain",
                label=domain.domain_name,
                value=domain.domain_id,
                filter_field="domains",
            )
        )
    for topic in catalog.topics:
        candidates.append(
            AutocompleteSuggestionDto(
                kind="topic",
                label=topic.topic_name,
                value=topic.topic_id,
                filter_field="topics",
            )
        )
    for collection in catalog.collections:
        candidates.append(
            AutocompleteSuggestionDto(
                kind="collection",
                label=collection.collection_name,
                value=collection.collection_id,
                filter_field="collections",
            )
        )
    candidates.extend(
        AutocompleteSuggestionDto(
            kind="sensitivity",
            label=value,
            value=value,
            filter_field="sensitivity_levels",
        )
        for value in catalog.sensitivity_levels
    )
    candidates.extend(
        AutocompleteSuggestionDto(
            kind="compliance",
            label=value,
            value=value,
            filter_field="compliance_policies",
        )
        for value in catalog.compliance_policies
    )
    candidates.extend(
        AutocompleteSuggestionDto(
            kind="source",
            label=_format_catalog_code(value),
            value=value,
            filter_field="source_systems",
        )
        for value in catalog.source_systems
    )
    candidates.extend(
        AutocompleteSuggestionDto(
            kind="file_type",
            label=value,
            value=value,
            filter_field="file_types",
        )
        for value in catalog.file_types
    )
    candidates.extend(
        AutocompleteSuggestionDto(
            kind="lifecycle",
            label=_format_catalog_code(value),
            value=value,
            filter_field="lifecycle_statuses",
        )
        for value in catalog.lifecycle_statuses
    )
    candidates.extend(
        AutocompleteSuggestionDto(
            kind="tag",
            label=value,
            value=value,
            filter_field="tags",
        )
        for value in catalog.tags
    )

    query_key = _autocomplete_key(query)
    ranked = [
        (suggestion, _autocomplete_rank(query_key, suggestion))
        for suggestion in candidates
        if _autocomplete_matches(query_key, suggestion)
    ]
    ranked.sort(key=lambda item: (item[1], _autocomplete_key(item[0].label)))
    return [suggestion for suggestion, _ in ranked[:limit]]


def _document_autocomplete_response(
    *,
    request: Request,
    query: str,
    person_id: str,
) -> SearchResponseDto | None:
    if len(query.strip()) < 2:
        return None

    search_request = SearchRequestDto(
        prompt=query,
        user=AuthContextDto(person_id=person_id),
        limit=10,
        debug=True,
    )
    try:
        return request.app.state.container.run_search_level1.run(request=search_request)
    except (PermissionError, InvalidIntentError, ModelNotAllowedError, ValueError):
        return None


def _document_autocomplete_suggestions(response: SearchResponseDto | None) -> list[AutocompleteSuggestionDto]:
    if not response or response.answer_type != "documents":
        return []

    suggestions: list[AutocompleteSuggestionDto] = []
    for document in response.results:
        if len(suggestions) >= 5:
            break
        if document.is_redacted or document.access.decision == "BLOCKED":
            continue
        suggestions.append(
            AutocompleteSuggestionDto(
                kind="document",
                label=document.title,
                value=document.title,
                doc_id=document.doc_id,
                access=document.access.decision,
            )
        )
    return suggestions


def _dedupe_autocomplete_suggestions(
    suggestions: list[AutocompleteSuggestionDto],
) -> list[AutocompleteSuggestionDto]:
    seen: set[tuple[str, str]] = set()
    deduped: list[AutocompleteSuggestionDto] = []
    for suggestion in suggestions:
        key = (suggestion.kind, suggestion.value)
        if key in seen:
            continue
        seen.add(key)
        deduped.append(suggestion)
    return deduped


def _autocomplete_matches(query_key: str, suggestion: AutocompleteSuggestionDto) -> bool:
    label_key = _autocomplete_key(suggestion.label)
    value_key = _autocomplete_key(suggestion.value)
    return query_key in label_key or query_key in value_key


def _autocomplete_rank(query_key: str, suggestion: AutocompleteSuggestionDto) -> tuple[int, int]:
    label_key = _autocomplete_key(suggestion.label)
    value_key = _autocomplete_key(suggestion.value)
    best_index = min(
        index for index in [label_key.find(query_key), value_key.find(query_key)] if index >= 0
    )
    kind_priority = {
        "topic": 0,
        "domain": 1,
        "document": 2,
        "collection": 3,
    }.get(suggestion.kind, 4)
    return (best_index, kind_priority)


def _autocomplete_key(value: str) -> str:
    normalized = unicodedata.normalize("NFD", value)
    without_accents = "".join(character for character in normalized if unicodedata.category(character) != "Mn")
    return without_accents.lower().strip()


def _format_catalog_code(value: str) -> str:
    if not value:
        return ""
    if value.isupper() and 2 <= len(value) <= 5:
        return value
    return " ".join(part.capitalize() for part in value.split("_") if part)
