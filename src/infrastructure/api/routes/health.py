"""Health route for the Bindex API."""

from __future__ import annotations

from fastapi import APIRouter


def build_router() -> APIRouter:
    """Create the health router without leaking FastAPI into application code."""

    router = APIRouter(tags=["health"])

    @router.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "service": "bindex-api"}

    return router
