"""Application port for guardrail security alerts."""

from __future__ import annotations

from abc import ABC, abstractmethod

from src.domain.entities.security_alert import SecurityAlert


class SecurityAlertRepository(ABC):
    """Persist minimal security alerts raised by guardrails."""

    @abstractmethod
    def create_security_alert(self, *, alert: SecurityAlert) -> SecurityAlert | None:
        """Create a SecurityAlert node and link it to Person when possible."""
