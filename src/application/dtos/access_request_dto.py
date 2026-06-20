"""DTOs for auditable temporary document access requests."""

from __future__ import annotations

from pydantic import BaseModel, Field


class CreateAccessRequestDto(BaseModel):
    """User input for requesting temporary READ access to a blocked document.

    The current demo flow auto-approves the request and writes an active
    ACCESS_OVERRIDE with a finite valid_until. Production deployments can keep
    this request contract and change the use case to PENDING until a real
    approver accepts or rejects it.
    """

    reason: str = Field(
        min_length=12,
        max_length=1000,
        description="Business justification for requesting access. Stored for audit.",
    )
    duration_hours: int = Field(
        default=24,
        ge=1,
        le=720,
        description="Temporary access duration in hours. Hard-limited to 30 days for demo safety.",
    )
    requested_access_level: str = Field(
        default="READ",
        pattern="^READ$",
        description="Requested access level. Bindex only supports READ for self-service requests.",
    )
    override_type: str = Field(
        default="JUSTIFIED_ACCESS_REQUEST",
        pattern="^JUSTIFIED_ACCESS_REQUEST$",
        description="Override category used to distinguish user-justified requests from break-glass access.",
    )


class AccessRequestDto(BaseModel):
    """Auditable result of a temporary access request."""

    request_id: str
    doc_id: str
    person_id: str
    status: str
    requested_access_level: str
    override_type: str
    reason: str
    duration_hours: int
    created_at: str
    decided_at: str | None = None
    approved_by: str | None = None
    valid_from: str | None = None
    valid_until: str | None = None
    override_id: str | None = None
    audit_id: str | None = None
    approval_mode: str
    message: str
