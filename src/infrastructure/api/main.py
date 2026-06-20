"""FastAPI application factory for Bindex."""

from __future__ import annotations

from contextlib import asynccontextmanager
from os import getenv

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.infrastructure.api.routes.documents import build_router as build_documents_router
from src.infrastructure.api.routes.health import build_router as build_health_router
from src.infrastructure.api.routes.reviews import build_router as build_reviews_router
from src.infrastructure.api.routes.search import build_router as build_search_router
from src.infrastructure.config.container import Container, build_container


DEFAULT_CORS_ORIGINS = "http://127.0.0.1:5173,http://localhost:5173"


@asynccontextmanager
async def app_lifespan(app: FastAPI):
    """Create and close infrastructure resources for the API process."""

    container = build_container()
    app.state.container = container
    try:
        yield
    finally:
        container.close()


def create_app(container: Container | None = None) -> FastAPI:
    """Create the FastAPI app and attach application use cases."""

    app = FastAPI(
        title="Bindex API",
        version="0.1.0",
        lifespan=None if container else app_lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origin_list(),
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "X-Bindex-Person-Id"],
    )
    if container:
        app.state.container = container
    app.include_router(build_health_router())
    app.include_router(build_search_router())
    app.include_router(build_documents_router())
    app.include_router(build_reviews_router())
    return app


def cors_origin_list() -> list[str]:
    """Return frontend origins allowed by the local API."""

    return [
        origin.strip()
        for origin in getenv("BINDEX_CORS_ORIGINS", DEFAULT_CORS_ORIGINS).split(",")
        if origin.strip()
    ]
