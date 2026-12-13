from functools import lru_cache

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_env: str = "development"
    database_url: str = "sqlite:///./smartcare.db"
    jwt_secret: str
    jwt_expire_minutes: int = 30
    cookie_secure: bool = False
    cors_origins: list[str] = ["http://localhost:5173"]
    auto_create_db: bool = True
    llm_api_url: str | None = None
    llm_api_key: str | None = None
    llm_model: str = "gpt-4o-mini"
    llm_timeout_seconds: float = 15.0
    email_api_url: str | None = None
    sms_api_url: str | None = None
    email_api_key: str | None = None
    sms_api_key: str | None = None
    paypal_client_id: str | None = None
    paypal_client_secret: str | None = None
    paypal_base_url: str = "https://api-m.sandbox.paypal.com"
    paypal_currency: str = "USD"
    payer_api_base_url: str | None = None
    payer_oauth_token_url: str | None = None
    payer_client_id: str | None = None
    payer_client_secret: str | None = None
    ocr_api_url: str | None = None
    ocr_api_key: str | None = None
    drug_reference_path: str = "drug_reference.json"
    trusted_proxy_ips: list[str] = ["127.0.0.1", "::1"]
    password_reset_url: str = "http://localhost:5173/login"
    database_pool_size: int = 10
    database_max_overflow: int = 20
    database_pool_recycle_seconds: int = 1800

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @field_validator("jwt_secret")
    @classmethod
    def validate_jwt_secret(cls, value: str) -> str:
        if len(value) < 32 or value.startswith("replace-with-"):
            raise ValueError("JWT_SECRET must be a non-placeholder value of at least 32 characters")
        return value

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, value):
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @field_validator("cors_origins")
    @classmethod
    def reject_wildcard_cors(cls, value: list[str]) -> list[str]:
        if "*" in value:
            raise ValueError("CORS_ORIGINS must contain exact HTTPS origins; wildcard origins are not permitted")
        return value

    @model_validator(mode="after")
    def validate_production_settings(self):
        if self.app_env == "production":
            if self.database_url.startswith("sqlite"):
                raise ValueError("Production requires PostgreSQL")
            if not self.database_url.startswith("postgresql"):
                raise ValueError("Production DATABASE_URL must use PostgreSQL")
            if not self.cookie_secure:
                raise ValueError("COOKIE_SECURE must be true in production")
            if not all(origin.startswith("https://") for origin in self.cors_origins):
                raise ValueError("Production CORS_ORIGINS must use HTTPS")
            if not self.password_reset_url.startswith("https://"):
                raise ValueError("Production PASSWORD_RESET_URL must use HTTPS")
        return self

    @field_validator("auto_create_db")
    @classmethod
    def restrict_auto_create(cls, value: bool, info) -> bool:
        if value and (
            info.data.get("app_env") == "production"
            or not info.data.get("database_url", "").startswith("sqlite")
        ):
            raise ValueError("AUTO_CREATE_DB is only permitted for local SQLite development; apply Alembic migrations")
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
