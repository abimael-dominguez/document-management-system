"""Security alert raised by Bindex guardrails."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class SecurityAlert:
    """Minimal audit record for a blocked attempt to bypass security controls.

    The alert stores an excerpt and hash of the prompt instead of protected
    document content. It is intended for security review, not for granting or
    denying document access.
    """

    alert_id: str
    person_id: str
    alert_type: str
    severity: str
    status: str
    prompt_excerpt: str
    prompt_hash: str
    trigger_terms: list[str] = field(default_factory=list)
    created_at: str | None = None
    endpoint: str | None = None
    thread_id: str | None = None
    audit_id: str | None = None
