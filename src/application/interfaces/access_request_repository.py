"""Application port for auditable temporary access requests."""

from __future__ import annotations

from abc import ABC, abstractmethod

from src.domain.entities.access_request import AccessRequest


class AccessRequestRepository(ABC):
    """Persist access requests and their resulting temporary overrides."""

    @abstractmethod
    def create_approved_access_request(
        self,
        *,
        request: AccessRequest,
    ) -> AccessRequest | None:
        """Create an AccessRequest node and its active ACCESS_OVERRIDE relationship.

        Returning None means the target person or document was not found at write time.
        """
