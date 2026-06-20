"""Error raised when a request selects a model outside the allowlist."""


class ModelNotAllowedError(ValueError):
    """Requested model is not included in the backend allowlist."""
