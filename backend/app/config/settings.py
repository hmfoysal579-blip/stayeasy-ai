from pydantic_settings import BaseSettings
from pydantic import Field, AliasChoices, SecretStr, field_validator
from functools import lru_cache
import logging


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    # Basic Application Settings
    app_name: str = Field(default="StayEasy.ai", env="APP_NAME")
    app_env: str = Field(default="development", env="APP_ENV")
    debug: bool = Field(default=True, env="DEBUG")

    # Database Configuration
    database_url: str = Field(default="sqlite:///./data/database/stayeasy.db", env="DATABASE_URL")

    # JWT Configuration
    jwt_secret_key: str = Field(default="change-this-in-development", env="JWT_SECRET_KEY")
    jwt_algorithm: str = Field(default="HS256", env="JWT_ALGORITHM")
    access_token_expire_minutes: int = Field(default=60, env="ACCESS_TOKEN_EXPIRE_MINUTES")

    # AI Configuration (Phase 4, Step 4.1) - foundation only.
    # AI is disabled by default. No AI calls in this step.
    # Provider integration = Step 4.2. Chat API = Step 4.3.
    # System prompts = Step 4.4. Context/RAG = Step 4.5.
    # These fields use validation_alias (Pydantic v2 non-deprecated pattern),
    # so they add no new deprecation warnings. Legacy OPENROUTER_API_KEY
    # and OPENROUTER_MODEL env vars are accepted via AliasChoices for
    # backward compatibility. The older env= fields above are intentionally
    # left as-is; a separate modernization step can migrate them all.
    # ai_api_key is SecretStr: masked in repr/logs, never serialized by
    # default, never exposed via any API response.
    ai_enabled: bool = Field(
        default=False,
        validation_alias="AI_ENABLED",
    )
    ai_provider: str = Field(
        default="openrouter",
        validation_alias="AI_PROVIDER",
    )
    ai_model: str = Field(
        default="",
        validation_alias=AliasChoices("AI_MODEL", "OPENROUTER_MODEL"),
    )
    ai_api_key: SecretStr = Field(
        default=SecretStr(""),
        validation_alias=AliasChoices("AI_API_KEY", "OPENROUTER_API_KEY"),
    )
    ai_base_url: str = Field(
        default="https://openrouter.ai/api/v1",
        validation_alias="AI_BASE_URL",
    )
    ai_timeout_seconds: int = Field(
        default=30,
        gt=0,
        validation_alias="AI_TIMEOUT_SECONDS",
    )
    ai_max_tokens: int = Field(
        default=1024,
        gt=0,
        validation_alias="AI_MAX_TOKENS",
    )
    ai_temperature: float = Field(
        default=0.7,
        ge=0.0,
        le=2.0,
        validation_alias="AI_TEMPERATURE",
    )

    # Documents storage (Phase 6.1)
    documents_storage_dir: str = Field(
        default="data/documents",
        validation_alias="DOCUMENTS_STORAGE_DIR",
    )

    # CORS
    # Embeddings (Phase 6.3)
    embedding_api_key: SecretStr = Field(
        default=SecretStr(""),
        validation_alias="EMBEDDING_API_KEY",
    )
    embedding_model: str = Field(
        default="text-embedding-3-small",
        validation_alias="EMBEDDING_MODEL",
    )
    embedding_dimensions: int = Field(
        default=1536,
        validation_alias="EMBEDDING_DIMENSIONS",
    )
    embedding_timeout_seconds: int = Field(
        default=60,
        validation_alias="EMBEDDING_TIMEOUT_SECONDS",
    )

    @field_validator("embedding_dimensions")
    @classmethod
    def _validate_embedding_dims(cls, v):
        if v != 1536:
            raise ValueError("embedding_dimensions must be 1536 per approved architecture")
        return v

    @field_validator("embedding_timeout_seconds")
    @classmethod
    def _validate_embedding_timeout(cls, v):
        if v <= 0:
            raise ValueError("embedding_timeout_seconds must be positive")
        return v

    # CORS
    cors_origins: list = Field(default=["http://localhost:3000", "http://localhost:5173"], env="CORS_ORIGINS")

    @field_validator("cors_origins")
    @classmethod
    def _normalize_cors_origins(cls, v):
        """Normalize CORS origins: strip whitespace and trailing slashes."""
        if not isinstance(v, list):
            return v
        return [str(o).strip().rstrip("/") for o in v if str(o).strip()]

    class Config:
        env_file = ".env"
        case_sensitive = False

    # ========================================================================
    # Environment mode helpers (Step 11.1)
    # ========================================================================

    def _env_lower(self) -> str:
        return (self.app_env or "").strip().lower()

    def is_production(self) -> bool:
        """True only when APP_ENV is exactly 'production' or 'prod'."""
        return self._env_lower() in {"production", "prod"}

    def is_development(self) -> bool:
        """True only when APP_ENV is exactly 'development' or 'dev'."""
        return self._env_lower() in {"development", "dev"}

    def is_testing(self) -> bool:
        """True when APP_ENV is exactly 'testing' or 'test'."""
        return self._env_lower() in {"testing", "test"}

    # ========================================================================
    # Production validation (Step 11.1)
    # ========================================================================

    def validate_production_ready(self) -> None:
        """Fail-fast on unsafe production configuration.

        Only raises when is_production() is True. In development, testing,
        or any other mode this returns immediately.

        Raises:
            ValueError: on any insecure or incomplete production setting.
        """
        if not self.is_production():
            return

        # 1. Debug must be off
        if self.debug:
            raise ValueError(
                "DEBUG must be False in production. "
                "Set DEBUG=false in .env before deploying."
            )

        # 2. JWT secret must be strong and non-default
        DEFAULT_JWT = "change-this-in-development"
        if self.jwt_secret_key == DEFAULT_JWT:
            raise ValueError(
                "JWT_SECRET_KEY is set to the development default. "
                "Generate a secure random value (>= 32 chars) before deploying."
            )
        if len(self.jwt_secret_key or "") < 32:
            raise ValueError(
                "JWT_SECRET_KEY must be at least 32 characters in production. "
                "Generate with: python -c \"import secrets; print(secrets.token_urlsafe(48))\""
            )

        # 3. CORS must be explicit (no wildcard)
        if not isinstance(self.cors_origins, list) or not self.cors_origins:
            raise ValueError(
                "CORS_ORIGINS must contain at least one explicit origin in production."
            )
        if "*" in self.cors_origins:
            raise ValueError(
                "CORS_ORIGINS must not contain '*' in production. "
                "List every trusted origin explicitly."
            )

        # 4. Database must be explicitly configured for production
        self.validate_database_ready()

        # 5. AI must be fully configured if enabled (delegates to existing check)
        self.validate_ai_ready()
    def validate_database_ready(self) -> None:
        """Fail-fast on unsafe production database configuration.

        SQLite is allowed in production but logs a loud warning (single-writer,
        limited concurrency). The default development DB path is rejected to
        force operators to make an explicit choice.
        """
        if not self.is_production():
            return

        url = (self.database_url or "").strip()
        if not url:
            raise ValueError(
                "DATABASE_URL must be set in production. "
                "Example: postgresql://user:pass@host:5432/stayeasy"
            )

        DEFAULT_DEV_DB = "sqlite:///./data/database/stayeasy.db"
        if url == DEFAULT_DEV_DB:
            raise ValueError(
                "DATABASE_URL must be explicitly overridden in production, "
                "not left at the development default. "
                "Point it at a dedicated production database."
            )

        if url.startswith("sqlite"):
            logging.getLogger(__name__).warning(
                "PRODUCTION is using SQLite. SQLite is single-writer; "
                "use postgresql:// for concurrent production workloads. "
                "Ensure automated backups are configured."
            )
    def validate_ai_ready(self) -> None:
        """Raise ValueError if AI is enabled but configuration is missing.

        Call this ONLY from AI provider code (Step 4.2+), never at app
        startup. If AI is disabled, this is a no-op.
        """
        if not self.ai_enabled:
            return
        if not self.ai_api_key.get_secret_value():
            raise ValueError(
                "AI is enabled but no API key is configured. "
                "Set AI_API_KEY (or legacy OPENROUTER_API_KEY) in .env."
            )
        if not self.ai_model:
            raise ValueError(
                "AI is enabled but no model is configured. "
                "Set AI_MODEL (or legacy OPENROUTER_MODEL) in .env."
            )


@lru_cache()
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()


settings = get_settings()
