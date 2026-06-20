"""Raised when the parsed search intent is unsupported or unsafe."""

from __future__ import annotations

from typing import Any


class InvalidIntentError(Exception):
    """The user prompt could not be converted into a supported search intent."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "invalid_intent",
        reason: str = "unsupported_intent",
        public_message: str | None = None,
        alert_type: str | None = None,
        severity: str | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.reason = reason
        self.public_message = public_message or message
        self.alert_type = alert_type
        self.severity = severity

    def to_api_detail(self) -> dict[str, Any]:
        detail: dict[str, Any] = {
            "code": self.code,
            "reason": self.reason,
            "message": self.public_message,
        }
        if self.alert_type:
            detail["alert_type"] = self.alert_type
        if self.severity:
            detail["severity"] = self.severity
        return detail
