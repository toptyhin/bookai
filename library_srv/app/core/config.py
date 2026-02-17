"""Application settings from environment."""
from functools import lru_cache
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@postgres-library:5432/library"
    SECRET_KEY: str = "change-me-in-production"
    CORS_ORIGINS: List[str] = ["http://localhost:5173", "http://localhost", "http://127.0.0.1"]

    REDIS_URL: str = "redis://redis:6379/0"

    S3_ENDPOINT_URL: str = "http://minio:9000"
    S3_ACCESS_KEY: str = "minioadmin"
    S3_SECRET_KEY: str = "minioadmin"
    S3_BUCKET: str = "books"
    S3_REGION: str = "us-east-1"

    QDRANT_URL: str = "http://qdrant:6333"
    QDRANT_COLLECTION: str = "book_chunks"
    QDRANT_VECTOR_SIZE: int = 1536
    # Path to embeddings response cache file (use path in volume for persistence in containers)
    EMBED_CACHE_PATH: str = "/tmp/embed_response_cache.json"

    INTERNAL_API_KEY: str = "change-internal-api-key"

    OPENAI_API_KEY: str = ""
    EMBEDDING_MODEL: str = "text-embedding-3-small"
    EMBEDDING_MODEL_OPENROUTER: str = "openai/text-embedding-3-small"
    OPENROUTER_API_KEY: str = ""
    OPENROUTER_LLM_MODEL: str = ""  # must be set via env, e.g. qwen/qwen3.5-plus-02-15
    OPENROUTER_LLM_CONTEXT_LENGTH: int = 8192  # tokens, e.g. 8192, 128000

    @property
    def DATABASE_URL_SYNC(self) -> str:
        """PostgreSQL URL for sync drivers (Celery worker)."""
        url = self.DATABASE_URL
        if "+asyncpg" in url:
            return url.replace("postgresql+asyncpg", "postgresql+psycopg2", 1)
        return url


@lru_cache
def get_settings() -> Settings:
    return Settings()
