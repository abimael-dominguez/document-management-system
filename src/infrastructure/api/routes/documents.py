"""Document routes for the Bindex API."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Header, HTTPException, Query, Request

from src.application.dtos.access_request_dto import CreateAccessRequestDto
from src.application.dtos.auth_context_dto import AuthContextDto
from src.application.dtos.review_dto import CreateReviewRequestDto, ReviewSort
from src.domain.exceptions.access_denied import AccessDeniedError
from src.domain.exceptions.review_errors import ReviewWriteNotAllowedError
from src.infrastructure.api.error_codes import (
    ACCESS_DENIED,
    DOCUMENT_NOT_FOUND,
    INVALID_REQUEST,
    MISSING_IDENTITY,
    REVIEW_WRITE_NOT_ALLOWED,
    UNKNOWN_USER,
)


def build_router() -> APIRouter:
    """Create protected document routes."""

    router = APIRouter(prefix="/documents", tags=["documents"])

    @router.get("/{doc_id}")
    def detail(
        doc_id: str,
        request: Request,
        x_bindex_person_id: Annotated[str | None, Header()] = None,
    ):
        if not x_bindex_person_id:
            raise HTTPException(status_code=401, detail=MISSING_IDENTITY)
        try:
            result = request.app.state.container.get_document_detail.run(
                doc_id=doc_id,
                user=AuthContextDto(person_id=x_bindex_person_id),
            )
        except PermissionError as exc:
            raise HTTPException(status_code=401, detail=UNKNOWN_USER) from exc
        except AccessDeniedError as exc:
            raise HTTPException(status_code=403, detail=ACCESS_DENIED) from exc
        if not result:
            raise HTTPException(status_code=404, detail=DOCUMENT_NOT_FOUND)
        return result

    @router.post("/{doc_id}/access-requests")
    def request_access(
        doc_id: str,
        body: CreateAccessRequestDto,
        request: Request,
        x_bindex_person_id: Annotated[str | None, Header()] = None,
    ):
        """Request temporary READ access to a blocked document."""

        if not x_bindex_person_id:
            raise HTTPException(status_code=401, detail=MISSING_IDENTITY)
        try:
            result = request.app.state.container.request_document_access.run(
                doc_id=doc_id,
                user=AuthContextDto(person_id=x_bindex_person_id),
                request=body,
            )
        except PermissionError as exc:
            raise HTTPException(status_code=401, detail=UNKNOWN_USER) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=INVALID_REQUEST) from exc
        if not result:
            raise HTTPException(status_code=404, detail=DOCUMENT_NOT_FOUND)
        return result

    @router.get("/{doc_id}/reviews")
    def reviews(
        doc_id: str,
        request: Request,
        x_bindex_person_id: Annotated[str | None, Header()] = None,
        sort: ReviewSort = Query(default="most_helpful"),
        q: str | None = Query(default=None),
        topic_id: str | None = Query(default=None),
        limit: int = Query(default=20, ge=1, le=50),
        cursor: str | None = Query(default=None),
    ):
        if not x_bindex_person_id:
            raise HTTPException(status_code=401, detail=MISSING_IDENTITY)
        try:
            result = request.app.state.container.list_document_reviews.run(
                doc_id=doc_id,
                user=AuthContextDto(person_id=x_bindex_person_id),
                sort=sort,
                query=q,
                topic_id=topic_id,
                limit=limit,
                cursor=cursor,
            )
        except PermissionError as exc:
            raise HTTPException(status_code=401, detail=UNKNOWN_USER) from exc
        except AccessDeniedError as exc:
            raise HTTPException(status_code=403, detail=ACCESS_DENIED) from exc
        if not result:
            raise HTTPException(status_code=404, detail=DOCUMENT_NOT_FOUND)
        return result

    @router.post("/{doc_id}/reviews")
    def create_review(
        doc_id: str,
        body: CreateReviewRequestDto,
        request: Request,
        x_bindex_person_id: Annotated[str | None, Header()] = None,
    ):
        if not x_bindex_person_id:
            raise HTTPException(status_code=401, detail=MISSING_IDENTITY)
        try:
            result = request.app.state.container.create_document_review.run(
                doc_id=doc_id,
                user=AuthContextDto(person_id=x_bindex_person_id),
                request=body,
            )
        except PermissionError as exc:
            raise HTTPException(status_code=401, detail=UNKNOWN_USER) from exc
        except ReviewWriteNotAllowedError as exc:
            raise HTTPException(status_code=403, detail=REVIEW_WRITE_NOT_ALLOWED) from exc
        except AccessDeniedError as exc:
            raise HTTPException(status_code=403, detail=ACCESS_DENIED) from exc
        if not result:
            raise HTTPException(status_code=404, detail=DOCUMENT_NOT_FOUND)
        return result

    return router
