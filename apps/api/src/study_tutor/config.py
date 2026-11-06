from functools import lru_cache

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration, read from environment variables prefixed with TUTOR_."""

    model_config = SettingsConfigDict(env_prefix="TUTOR_", env_file=".env", extra="ignore")

    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen3:4b"
    llm_timeout_seconds: float = Field(default=60.0, gt=0)
    llm_max_retries: int = Field(default=2, ge=0, le=5)

    database_path: str = "data/tutor.db"
    checkpoint_path: str = "data/checkpoints.db"

    jwt_secret: SecretStr
    jwt_ttl_minutes: int = Field(default=60 * 24 * 7, gt=0)
    cookie_secure: bool = False

    cors_origins: list[str] = ["http://localhost:5173"]
    max_topics_per_session: int = Field(default=3, ge=1, le=10)

    embedding_model: str = "nomic-embed-text"
    chroma_path: str = "data/chroma"
    max_upload_mb: int = Field(default=5, ge=1, le=50)

    @field_validator("jwt_secret")
    @classmethod
    def _secret_long_enough(cls, value: SecretStr) -> SecretStr:
        if len(value.get_secret_value()) < 32:
            raise ValueError("TUTOR_JWT_SECRET must be at least 32 characters")
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()  # jwt_secret comes from the environment / .env
