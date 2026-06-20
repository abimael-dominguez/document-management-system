"""Organizational access policy attached to a document."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class OrgAccessPolicy:
    """ABAC allow or deny rule for one organization identifier."""

    policy: str
    org_id: str
    org_level: str | None = None
