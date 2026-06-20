"""DTOs for model selection exposed to clients."""

from __future__ import annotations

from pydantic import BaseModel, Field


class ModelConfigDto(BaseModel):
    """Allowed LLM models and the backend default model."""

    default_model: str
    synthesis_default_model: str | None = None
    allowed_models: list[str] = Field(default_factory=list)
