from functools import lru_cache
from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    app_name: str = "UPI Payment Link Platform"
    environment: str = "development"
    debug: bool = False
    log_level: str = "INFO"

    # Security & JWT
    secret_key: str = "dev-insecure-change-me-at-least-32-bytes-long"
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 15
    refresh_token_days: int = 7
    cookie_secure: bool = False
    cookie_samesite: str = "lax"

    # Login Throttling
    max_failed_login_attempts: int = 5
    account_lockout_minutes: int = 15

    # MongoDB
    mongodb_uri: str = "mongodb://127.0.0.1:27017"
    mongodb_db_name: str = "upipay"
    mongodb_max_pool_size: int = 50
    mongodb_min_pool_size: int = 5

    # Frontend & CORS
    frontend_url: str = "http://localhost:5173"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Razorpay Payment Provider
    razorpay_base_url: str = "https://api.razorpay.com/v1"
    razorpay_key_id: str = ""
    razorpay_key_secret: str = ""
    razorpay_webhook_secret: str = ""
    razorpay_upi_only_default: bool = False
    razorpay_timeout_seconds: float = 15.0

    # Email / SMTP (empty SMTP_HOST logs redacted links to dev outbox)
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from_email: str = "no-reply@example.com"
    smtp_use_tls: bool = True

    # Optional initial admin bootstrap (only created if no admin exists)
    bootstrap_admin_email: str = ""
    bootstrap_admin_password: str = ""
    bootstrap_admin_name: str = "Platform Admin"

    # Token TTLs
    email_verification_hours: int = 24
    password_reset_minutes: int = 30

    # Rate Limiting
    rate_limit_enabled: bool = True

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @field_validator("environment")
    @classmethod
    def validate_environment(cls, value: str) -> str:
        allowed = {"development", "test", "staging", "production"}
        normalized = value.lower().strip()
        if normalized not in allowed:
            raise ValueError(f"ENVIRONMENT must be one of {sorted(allowed)}")
        return normalized

    @model_validator(mode="after")
    def validate_production_guards(self) -> "Settings":
        if self.environment in {"staging", "production"}:
            if (
                not self.secret_key
                or len(self.secret_key) < 32
                or "REPLACE_WITH" in self.secret_key
                or "dev-insecure" in self.secret_key
            ):
                raise ValueError("Production/staging requires a strong SECRET_KEY (>= 32 random chars).")
            if not self.cookie_secure:
                raise ValueError("COOKIE_SECURE must be true in staging/production.")
            if "*" in self.cors_origins_list:
                raise ValueError("Wildcard CORS origins are forbidden in staging/production.")
            if not self.mongodb_uri.startswith(("mongodb://", "mongodb+srv://")):
                raise ValueError("Staging/production requires a valid MongoDB connection URI.")
        return self

    @property
    def cors_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def is_production(self) -> bool:
        return self.environment in {"staging", "production"}


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
