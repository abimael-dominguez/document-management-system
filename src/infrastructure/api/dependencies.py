"""FastAPI dependencies for Bindex routes."""

from __future__ import annotations

from typing import Annotated

from fastapi import Header, HTTPException, Request

from src.application.dtos.auth_context_dto import AuthContextDto
from src.infrastructure.api.error_codes import MISSING_IDENTITY
from src.infrastructure.config.container import Container


def get_container(request: Request) -> Container:
    """Return the application container attached to the FastAPI app."""

    return request.app.state.container


def get_auth_context(
    x_bindex_person_id: Annotated[str | None, Header()] = None,
) -> AuthContextDto:
    """Build auth context from the local development identity header."""

    if not x_bindex_person_id:
        raise HTTPException(status_code=401, detail=MISSING_IDENTITY)
    return AuthContextDto(person_id=x_bindex_person_id)


ContainerDependency = Annotated[Container, get_container]
