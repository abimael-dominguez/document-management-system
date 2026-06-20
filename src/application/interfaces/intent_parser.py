"""Application port for natural-language intent parsing."""

from __future__ import annotations

from abc import ABC, abstractmethod

from src.application.dtos.catalog_context_dto import CatalogContextDto
from src.application.dtos.search_intent_dto import SearchIntentDto


class IntentParser(ABC):
    """Convert a user prompt into a catalog-backed structured intent."""

    @abstractmethod
    def parse(self, *, prompt: str, catalog: CatalogContextDto, model: str) -> SearchIntentDto:
        """Return a structured intent without generating query code."""
