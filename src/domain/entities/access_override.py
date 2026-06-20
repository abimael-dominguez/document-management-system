"""Temporary access override attached to a document."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class AccessOverride:
    """Approved exceptional access that may temporarily supersede org DENY.

    Runtime access requests create the same relationship shape as static source
    overrides, so the ABAC resolver only needs to validate approval, reason and
    the active validity window.
    """

    override_id: str
    access_level: str | None = None
    reason: str | None = None
    approved_by: str | None = None
    valid_from: str | datetime | None = None
    valid_until: str | datetime | None = None
    active: bool | str | None = None
    override_type: str | None = None
    request_id: str | None = None
    request_status: str | None = None
    audit_id: str | None = None
    approval_mode: str | None = None
