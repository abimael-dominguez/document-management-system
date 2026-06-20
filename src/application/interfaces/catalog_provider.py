"""Application port for graph catalog values."""

from __future__ import annotations

from abc import ABC, abstractmethod

from src.application.dtos.catalog_context_dto import CatalogContextDto


class CatalogProvider(ABC):
    """Load allowed search values from the graph or another catalog source."""

    @abstractmethod
    def get_search_context(self) -> CatalogContextDto:
        """Return catalog values for prompt parsing and frontend filters."""
