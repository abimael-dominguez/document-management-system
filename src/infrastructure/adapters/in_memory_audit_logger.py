"""Simple audit logger used for local development and tests."""

from __future__ import annotations

from typing import Any
from uuid import uuid4

from src.application.interfaces.audit_logger import AuditLogger


class InMemoryAuditLogger(AuditLogger):
    """Keep local demo audit events in memory and return stable event IDs."""

    def __init__(self) -> None:
        self.events: list[dict[str, Any]] = []

    def record_event(self, *, event_type: str, payload: dict[str, Any]) -> str:
        """Store an event in memory."""

        audit_id = f"audit_{uuid4().hex}"
        self.events.append({"audit_id": audit_id, "event_type": event_type, "payload": payload})
        return audit_id
