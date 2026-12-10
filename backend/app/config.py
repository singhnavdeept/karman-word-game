from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Kármán"
    environment: str = "development"
    database_url: str = "postgresql+asyncpg://karman:karman@localhost:5432/karman"
    redis_url: str = "redis://localhost:6379/0"

    admin_api_key: str = "dev-admin-key-change-me"
    device_signing_secret: str = "dev-device-secret-change-me"

    # ML / Embeddings / LLM validation interfaces
    embedding_backend: str = "sentence_transformer"  # "sentence_transformer" | "hash"
    embedding_model_name: str = "sentence-transformers/all-MiniLM-L6-v2"
    embedding_dim: int = 384

    rarity_backend: str = "prompt_conditioned"  # "prompt_conditioned" | "wordfreq"
    validation_llm_endpoint: str = ""
    validation_llm_api_key: str = ""
    validation_llm_model: str = "gpt-4o-mini"

    # Default scoring version
    default_scoring_version: str = "scoring_v2"

    # CORS
    cors_origins: str = "http://localhost:5173,http://localhost:3000,http://localhost:8080"


@lru_cache
def get_settings() -> Settings:
    return Settings()
