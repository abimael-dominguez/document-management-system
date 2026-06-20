"""ASGI entrypoint and local runner for the Bindex API."""

from __future__ import annotations

from src.infrastructure.api.main import create_app
from src.infrastructure.config.settings import Settings


app = create_app()
"""FastAPI ASGI application used by Uvicorn and future container entrypoints."""


def main() -> None:
    """Start the local Uvicorn server without auto-reload."""

    import uvicorn

    settings = Settings()
    uvicorn.run(app, host=settings.bindex_api_host, port=settings.bindex_api_port)


if __name__ == "__main__":
    main()
