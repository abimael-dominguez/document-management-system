"""Application DTO for the authenticated user."""

from __future__ import annotations

from pydantic import BaseModel, Field


class AuthContextDto(BaseModel):
    """Authenticated user identity accepted by application use cases."""

    person_id: str = Field(min_length=1)
    organization_area: str | None = None
    organization_unit: str | None = None
    organization_subunit: str | None = None
