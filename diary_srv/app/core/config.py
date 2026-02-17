"""Application settings from environment."""
from functools import lru_cache
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@postgres-diary:5432/diary"
    SECRET_KEY: str = "change-me-in-production"
    CORS_ORIGINS: List[str] = ["http://localhost:5173", "http://localhost", "http://127.0.0.1"]

    REDIS_URL: str = "redis://redis:6379/0"

    LIBRARY_SERVICE_URL: str = "http://library-service:8002"
    DIARY_SERVICE_URL: str = "http://diary-service:8003"  # self URL for worker callbacks
    INTERNAL_API_KEY: str = "change-internal-api-key"

    OPENROUTER_API_KEY: str = ""
    OPENROUTER_LLM_MODEL: str = "upstage/solar-pro-3:free"
    OPENROUTER_IMAGE_MODEL: str = "black-forest-labs/flux.2-klein-4b"

    S3_ENDPOINT_URL: str = "http://minio:9000"
    S3_ACCESS_KEY: str = "minioadmin"
    S3_SECRET_KEY: str = "minioadmin"
    S3_BUCKET: str = "diary"
    S3_REGION: str = "us-east-1"
    S3_DIARY_IMAGES_PREFIX: str = "diary-images"
    S3_AVATAR_IMAGES_PREFIX: str = "character-avatars"
    # Public URL for storage (Traefik /storage proxy). Used for image_url in API responses.
    # Dev: http://localhost/storage  Prod: https://your-domain.com/storage
    STORAGE_PUBLIC_URL: str = "http://localhost/storage"

    # Instagram Graph API (optional): post diary entry to Instagram after image_done
    INSTAGRAM_ENABLED: bool = False
    INSTAGRAM_ACCESS_TOKEN: str = ""
    INSTAGRAM_USER_ID: str = ""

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
