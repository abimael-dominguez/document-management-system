"""Application port for search audit events."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


class AuditLogger(ABC):
    """Persist audit details for search workflows and access requests."""

    @abstractmethod
    def record_event(self, *, event_type: str, payload: dict[str, Any]) -> str:
        """Store an audit event and return its identifier."""
