"""Access decision returned by the ABAC policy service."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class AccessDecision:
    """Final authorization result for one user-document pair."""

    allowed: bool
    decision: str
    reason: str
    access_level: str | None = None
    override_id: str | None = None
    override_type: str | None = None
    request_id: str | None = None
    request_status: str | None = None
    valid_from: str | None = None
    valid_until: str | None = None
    approved_by: str | None = None
    audit_id: str | None = None
    approval_mode: str | None = None
