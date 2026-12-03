"""Configuration Management"""
from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from functools import lru_cache
import os

_ENV_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")

class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=_ENV_FILE,
        case_sensitive=True,
        extra="ignore",
    )

    # API Settings
    API_TITLE: str = "E-commerce AI Operations Agent"
    API_VERSION: str = "1.0.0"
    ENVIRONMENT: str = "development"
    
    # Database
    DATABASE_URL: str = os.getenv(
        "DATABASE_URL",
        "sqlite:///./ecommerce_ai.db"
    )

    @field_validator("DATABASE_URL")
    @classmethod
    def use_local_database_for_template_url(cls, value: str) -> str:
        """Let an unedited .env.example boot locally instead of failing on its fake URL."""
        template_markers = (
            "user:password@host.neon.tech",
            "user:password@localhost",
            "your-db-url",
            "your_connection_string",
        )
        if any(marker in value for marker in template_markers):
            return "sqlite:///./ecommerce_ai.db"
        return value
    
    # CORS
    CORS_ORIGINS: list[str] = ["*"]
    
    # Logging
    LOG_LEVEL: str = "INFO"
    
    # Features
    ENABLE_CORS: bool = True

    # LLM - Groq
    GROQ_API_KEY: str = ""
    GROQ_MODEL: str = "llama-3.3-70b-versatile"
    GROQ_TEMPERATURE: float = 0.3
    GROQ_MAX_TOKENS: int = 2000

    # Auth
    SECRET_KEY: str = "insecure-dev-secret-change-me"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_HOURS: int = 24

    @model_validator(mode="after")
    def validate_production_security(self):
        if self.ENVIRONMENT.lower() != "production":
            return self
        if self.DATABASE_URL.startswith("sqlite"):
            raise ValueError("Production requires PostgreSQL DATABASE_URL")
        if self.SECRET_KEY == "insecure-dev-secret-change-me" or len(self.SECRET_KEY) < 32:
            raise ValueError("Production requires a strong SECRET_KEY")
        if not self.CORS_ORIGINS or "*" in self.CORS_ORIGINS:
            raise ValueError("Production requires explicit CORS_ORIGINS")
        return self

    @field_validator("GROQ_API_KEY")
    @classmethod
    def ignore_template_groq_key(cls, value: str) -> str:
        """Do not send requests with the sample key from .env.example."""
        template_markers = ("your_key", "your-key", "your_groq", "placeholder", "replace_with")
        normalized = value.strip().lower()
        if normalized in {"gsk_your_key_here", "your_groq_api_key", "your-api-key"} or any(
            marker in normalized for marker in template_markers
        ):
            return ""
        return value

@lru_cache()
def get_settings() -> Settings:
    return Settings()

settings = get_settings()
