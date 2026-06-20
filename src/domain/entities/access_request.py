"""Auditable request for temporary document access."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class AccessRequest:
    """Domain model persisted as an AccessRequest node in Neo4j.

    The request captures who asked for access, which document was requested,
    why it was requested, the approval state, and the temporary validity window
    used to create the paired ACCESS_OVERRIDE relationship.
    """

    request_id: str
    doc_id: str
    person_id: str
    status: str
    requested_access_level: str
    override_type: str
    reason: str
    duration_hours: int
    created_at: str
    approval_mode: str
    message: str
    decided_at: str | None = None
    approved_by: str | None = None
    valid_from: str | None = None
    valid_until: str | None = None
    override_id: str | None = None
    audit_id: str | None = None
