"""Use case for reading search catalogs."""

from __future__ import annotations

from src.application.dtos.catalog_context_dto import CatalogContextDto
from src.application.interfaces.catalog_provider import CatalogProvider


class GetSearchContextUseCase:
    """Return catalog values available for search and intent parsing."""

    def __init__(self, *, catalog_provider: CatalogProvider) -> None:
        self._catalog_provider = catalog_provider

    def run(self) -> CatalogContextDto:
        """Return search context catalogs."""

        return self._catalog_provider.get_search_context()
