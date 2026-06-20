"""Environment settings for the Bindex API."""

from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings loaded from environment variables."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    bindex_api_host: str = "127.0.0.1"
    bindex_api_port: int = 8000
    bindex_cors_origins: str = "http://127.0.0.1:5173,http://localhost:5173"
    bindex_debug_responses: bool = False
    openai_api_key: str | None = None
    openai_base_url: str | None = None
    openai_model: str = "gpt-4.1"
    openai_synthesis_model: str = "gpt-5.5"
    openai_allowed_models: str = "gpt-4.1-nano,gpt-4.1-mini,gpt-4.1,gpt-4o-mini,gpt-4o,gpt-5.5"
    openai_embedding_model: str = "text-embedding-3-large"
    openai_embedding_dimensions: int = 1024
    search_level2_semantic_min_score: float = 0.68
    search_level2_semantic_confident_score: float = 0.72
    postgres_dsn: str | None = None
    postgres_pool_min_size: int = 1
    postgres_pool_max_size: int = 5
    neo4j_uri: str
    neo4j_username: str
    neo4j_password: str
    neo4j_database: str | None = None

    def allowed_openai_model_list(self) -> list[str]:
        """Return configured OpenAI model IDs without empty values."""

        return [
            model.strip()
            for model in self.openai_allowed_models.split(",")
            if model.strip()
        ]

    def cors_origin_list(self) -> list[str]:
        """Return frontend origins allowed by the local API."""

        return [
            origin.strip()
            for origin in self.bindex_cors_origins.split(",")
            if origin.strip()
        ]
