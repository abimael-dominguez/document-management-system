"""Raised when an authenticated user cannot access a document."""


class AccessDeniedError(Exception):
    """The effective ABAC decision denied access to the requested document."""
