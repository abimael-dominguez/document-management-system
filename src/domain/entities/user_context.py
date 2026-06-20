"""Authenticated user context used for authorization decisions."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class UserContext:
    """Identity and organization values supplied by the trusted auth adapter."""

    person_id: str
    organization_area: str | None = None
    organization_unit: str | None = None
    organization_subunit: str | None = None

    def org_values(self) -> set[str]:
        """Return non-empty organization identifiers for policy matching."""

        return {
            value
            for value in [
                self.organization_area,
                self.organization_unit,
                self.organization_subunit,
            ]
            if value
        }
