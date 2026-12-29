from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables or .env."""

    app_name: str = "AI Business Desk"
    debug: bool = False
    database_url: str
    cloudru_api_key: SecretStr | None = None
    cloudru_model: str = "GigaChat/GigaChat-4-708B-A41"
    cloudru_base_url: str = "https://foundation-models.api.cloud.ru/v1"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="ignore",
    )


settings = Settings()


