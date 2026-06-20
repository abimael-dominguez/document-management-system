"""Review vote routes for the Bindex API."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Header, HTTPException, Request

from src.application.dtos.auth_context_dto import AuthContextDto
from src.application.dtos.review_dto import CreateReviewReportRequestDto, SetReviewVoteRequestDto
from src.domain.exceptions.access_denied import AccessDeniedError
from src.domain.exceptions.review_errors import (
    InvalidReviewVoteValueError,
    ReviewNotFoundError,
    ReviewSelfVoteNotAllowedError,
)
from src.infrastructure.api.error_codes import (
    ACCESS_DENIED,
    INVALID_VOTE_VALUE,
    MISSING_IDENTITY,
    REVIEW_NOT_FOUND,
    REVIEW_SELF_VOTE_NOT_ALLOWED,
    UNKNOWN_USER,
)


def build_router() -> APIRouter:
    """Create protected review mutation routes."""

    router = APIRouter(prefix="/reviews", tags=["reviews"])

    @router.put("/{review_id}/vote")
    def set_vote(
        review_id: str,
        body: SetReviewVoteRequestDto,
        request: Request,
        x_bindex_person_id: Annotated[str | None, Header()] = None,
    ):
        if not x_bindex_person_id:
            raise HTTPException(status_code=401, detail=MISSING_IDENTITY)
        try:
            return request.app.state.container.set_review_vote.run(
                review_id=review_id,
                user=AuthContextDto(person_id=x_bindex_person_id),
                request=body,
            )
        except PermissionError as exc:
            raise HTTPException(status_code=401, detail=UNKNOWN_USER) from exc
        except ReviewNotFoundError as exc:
            raise HTTPException(status_code=404, detail=REVIEW_NOT_FOUND) from exc
        except InvalidReviewVoteValueError as exc:
            raise HTTPException(status_code=400, detail=INVALID_VOTE_VALUE) from exc
        except ReviewSelfVoteNotAllowedError as exc:
            raise HTTPException(status_code=403, detail=REVIEW_SELF_VOTE_NOT_ALLOWED) from exc
        except AccessDeniedError as exc:
            raise HTTPException(status_code=403, detail=ACCESS_DENIED) from exc

    @router.delete("/{review_id}/vote")
    def delete_vote(
        review_id: str,
        request: Request,
        x_bindex_person_id: Annotated[str | None, Header()] = None,
    ):
        if not x_bindex_person_id:
            raise HTTPException(status_code=401, detail=MISSING_IDENTITY)
        try:
            return request.app.state.container.delete_review_vote.run(
                review_id=review_id,
                user=AuthContextDto(person_id=x_bindex_person_id),
            )
        except PermissionError as exc:
            raise HTTPException(status_code=401, detail=UNKNOWN_USER) from exc
        except ReviewNotFoundError as exc:
            raise HTTPException(status_code=404, detail=REVIEW_NOT_FOUND) from exc
        except AccessDeniedError as exc:
            raise HTTPException(status_code=403, detail=ACCESS_DENIED) from exc

    @router.post("/{review_id}/report")
    def report_review(
        review_id: str,
        body: CreateReviewReportRequestDto,
        request: Request,
        x_bindex_person_id: Annotated[str | None, Header()] = None,
    ):
        """Create a non-destructive moderation report for one visible review."""

        if not x_bindex_person_id:
            raise HTTPException(status_code=401, detail=MISSING_IDENTITY)
        try:
            return request.app.state.container.report_review.run(
                review_id=review_id,
                user=AuthContextDto(person_id=x_bindex_person_id),
                request=body,
            )
        except PermissionError as exc:
            raise HTTPException(status_code=401, detail=UNKNOWN_USER) from exc
        except ReviewNotFoundError as exc:
            raise HTTPException(status_code=404, detail=REVIEW_NOT_FOUND) from exc
        except AccessDeniedError as exc:
            raise HTTPException(status_code=403, detail=ACCESS_DENIED) from exc

    return router
