from pathlib import Path

from pydantic import Field, PostgresDsn, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", hide_input_in_errors=True)

    database_url: PostgresDsn   # PostgresDsn verifies the validity of postgres db url
    secret_key: SecretStr = Field(min_length=32)
    algorithm: str = "HS256"
    access_token_expire_minutes: int = Field(default=15, gt=0)
    refresh_token_expire_days: int = Field(default=7, gt=0)
    session_max_age_days: int = Field(default=30, gt=0)
    app_origin: str = "http://127.0.0.1:8000"

    smtp_host: str
    smtp_port: int
    smtp_username: str
    smtp_password: SecretStr
    email_from: str

    email_verification_expire_hours: int = 24
    password_reset_expire_minutes: int = 15

    email_cooldown_seconds: int = 60

    storage_dir: Path = Path("storage")
    max_certificate_size: int = Field(
        default=5 * 1024 * 1024,
        gt=0,
    )


settings = Settings()