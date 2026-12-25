from pydantic import Field, PostgresDsn, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        hide_input_in_errors=True
    )

    database_url: PostgresDsn  # verifies the database url whether it is valid or not
    secret_key: SecretStr = Field(min_length=32)
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 15
    app_origin: str = "http://127.0.0.1:8000"


settings = Settings()