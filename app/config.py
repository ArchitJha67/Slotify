from pydantic import PostgresDsn
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        hide_input_in_errors=True
    )

    database_url: PostgresDsn  # verifies the database url whether it is valid or not


settings = Settings()