from functools import lru_cache
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # App
    APP_NAME: str = "Hermes Cloud API"
    ENVIRONMENT: str = "production"
    DOMAIN_NAME: str = "localhost"
    CORS_ORIGINS: str = "http://localhost:3000"

    # Database
    DATABASE_URL: str = "postgresql+asyncpg://hermes_admin:changeme@postgres:5432/hermes_cloud"

    # Security / Auth
    JWT_SECRET_KEY: str = "dev-only-change-in-production-64-chars-minimum-secret-key"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 720
    COOKIE_SECURE: bool = False

    # Initial Super Admin Bootstrap
    INITIAL_ADMIN_EMAIL: str = "admin@hermescloud.com"
    INITIAL_ADMIN_PASSWORD: str = "ChangeMe123!"
    INITIAL_ADMIN_NAME: str = "Super Admin"

    # Hermes Agent Runtime
    HERMES_API_URL: str = "http://hermes-agent:8642"
    HERMES_API_KEY: str = ""
    HERMES_DEFAULT_MODEL: str = "gpt-4o"
    HERMES_DATA_DIR: str = "/hermes-data"
    HERMES_CONTAINER_NAME: str = "hermes-agent"
    HERMES_CONTROL_URL: str = ""
    # Fernet key for API keys stored in PostgreSQL (derived from JWT_SECRET_KEY when empty)
    CREDENTIALS_ENCRYPTION_KEY: str = ""
    OPENAI_API_KEY: str = ""

    # Telegram
    TELEGRAM_ENABLED: bool = False
    TELEGRAM_BOT_TOKEN: str = ""
    TELEGRAM_WEBHOOK_SECRET: str = ""

    # WhatsApp Business Cloud API
    WHATSAPP_ENABLED: bool = False
    WHATSAPP_BUSINESS_ACCOUNT_ID: str = ""
    WHATSAPP_PHONE_NUMBER_ID: str = ""
    WHATSAPP_ACCESS_TOKEN: str = ""
    WHATSAPP_APP_SECRET: str = ""
    WHATSAPP_VERIFY_TOKEN: str = ""

    # Retention
    BACKUP_RETENTION_DAYS: int = 14
    LOG_RETENTION_DAYS: int = 30

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
