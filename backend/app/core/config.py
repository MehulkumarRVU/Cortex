import secrets
from functools import lru_cache
from pathlib import Path

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[3] / ".env",
        extra="ignore",
    )

    app_name: str = "Cortex API"
    environment: str = "development"
    secret_key: str = ""
    database_url: str = "sqlite:///./cortex.db"
    upload_dir: Path = Path("./data/uploads")
    max_upload_bytes: int = 25 * 1024 * 1024
    openai_api_key: str | None = None
    embedding_model: str = "text-embedding-3-small"
    embedding_api_url: str = "https://api.openai.com/v1/embeddings"
    llm_api_key: str | None = None
    llm_model: str = "gpt-4o-mini"
    llm_api_url: str = "https://api.openai.com/v1/chat/completions"
    celery_broker_url: str = "redis://localhost:6379/0"
    celery_result_backend: str = "redis://localhost:6379/1"
    task_queue_enabled: bool = False
    clamav_host: str | None = None
    clamav_port: int = 3310
    ocr_enabled: bool = False
    tesseract_cmd: str | None = None
    frontend_origin: str = "http://localhost:3000"

    @model_validator(mode="after")
    def production_requires_explicit_secrets(self):
        if self.environment.lower() in {"production", "prod"}:
            if len(self.secret_key) < 40 or self.secret_key.lower().startswith("replace-this"):
                raise ValueError("Production SECRET_KEY must contain at least 40 characters.")
            if not self.task_queue_enabled:
                raise ValueError("Document task queue must be enabled in production.")
            if not self.clamav_host:
                raise ValueError("CLAMAV_HOST must point to a malware scanner in production.")
            if not self.database_url.startswith(("postgresql://", "postgresql+psycopg://")):
                raise ValueError("Production DATABASE_URL must use PostgreSQL.")
        elif not self.secret_key:
            self.secret_key = secrets.token_urlsafe(48)
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
