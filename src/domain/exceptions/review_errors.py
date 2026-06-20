"""Review-specific domain errors surfaced as stable API codes."""

from __future__ import annotations


class ReviewNotFoundError(Exception):
    """Raised when a requested review does not exist."""


class ReviewWriteNotAllowedError(Exception):
    """Raised when a user can read a document but cannot review it."""


class InvalidReviewVoteValueError(Exception):
    """Raised when a vote value is outside the allowed review vote contract."""


class ReviewSelfVoteNotAllowedError(Exception):
    """Raised when a user attempts to vote on their own review."""
