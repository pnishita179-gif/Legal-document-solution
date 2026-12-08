"""Environment-based configuration."""
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(BASE_DIR / ".env", BASE_DIR.parent / ".env"), extra="ignore")

    APP_NAME: str = "Legal Document Intelligence Solution"
    ENVIRONMENT: str = "development"
    API_PREFIX: str = "/api/v1"
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:8080"

    # Database. Set DATABASE_URL directly, or set POSTGRES_HOST (+ user/password/db) and the URL is built for you,
    # with special characters in the password escaped. Without either, a local SQLite file is used.
    DATABASE_URL: str = ""
    POSTGRES_HOST: str = ""
    POSTGRES_PORT: int = 5432
    POSTGRES_USER: str = "lexora"
    POSTGRES_PASSWORD: str = "lexora"
    POSTGRES_DB: str = "lexora"

    JWT_SECRET: str = "change-me-in-production-please-32-bytes-min"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_MINUTES: int = 30
    REFRESH_TOKEN_DAYS: int = 7
    PASSWORD_RESET_MINUTES: int = 30

    # Background jobs run on a thread inside the API. RUN_JOBS_INLINE=true runs them synchronously (tests).
    RUN_JOBS_INLINE: bool = False
    RUN_SCHEDULER: bool = True  # hourly contract reminders and overdue-review escalation

    # Uploaded originals are stored here (mount a Docker volume on this path in deployment)
    STORAGE_DIR: str = str(BASE_DIR / "data" / "storage")
    DOWNLOAD_URL_SECONDS: int = 300

    # IBM watsonx.ai
    WATSONX_API_KEY: str = ""
    WATSONX_URL: str = "https://us-south.ml.cloud.ibm.com"
    WATSONX_PROJECT_ID: str = ""
    WATSONX_MODEL_ID: str = "meta-llama/llama-4-maverick-17b-128e-instruct-fp8"
    WATSONX_EMBEDDING_MODEL_ID: str = "ibm/granite-embedding-278m-multilingual"
    WATSONX_TIMEOUT_SECONDS: int = 60
    WATSONX_MAX_RETRIES: int = 2
    # Explicit opt-in to labelled demo AI when watsonx credentials are missing.
    AI_DEMO_MODE: bool = True

    # Upload limits / ZIP-bomb protection
    MAX_UPLOAD_MB: int = 25
    MAX_ZIP_UNCOMPRESSED_MB: int = 200
    MAX_ZIP_RATIO: int = 100
    MAX_ZIP_ENTRIES: int = 2000

    TESSERACT_CMD: str = ""

    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM: str = "lexora@example.com"
    SMTP_TLS: bool = True

    RATE_LIMIT_PER_MINUTE: int = 300
    LOGIN_RATE_LIMIT_PER_MINUTE: int = 10

    SEED_DEMO_DATA: bool = True
    FRONTEND_URL: str = "http://localhost:5173"

    @model_validator(mode="after")
    def _database_url(self):
        if not self.DATABASE_URL:
            if self.POSTGRES_HOST:
                self.DATABASE_URL = (f"postgresql+psycopg://{quote(self.POSTGRES_USER, safe='')}:{quote(self.POSTGRES_PASSWORD, safe='')}"
                                     f"@{self.POSTGRES_HOST}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}")
            else:
                self.DATABASE_URL = f"sqlite:///{(BASE_DIR / 'data' / 'lexora.db').as_posix()}"
        return self

    @property
    def watsonx_configured(self) -> bool:
        return bool(self.WATSONX_API_KEY and self.WATSONX_PROJECT_ID and self.WATSONX_URL)

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def max_upload_bytes(self) -> int:
        return self.MAX_UPLOAD_MB * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
