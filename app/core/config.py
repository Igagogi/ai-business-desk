from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables or .env."""

    app_name: str = "AI Business Desk"
    debug: bool = False
    database_url: str
    groq_api_key: SecretStr | None = None
    groq_model: str | None = None
    groq_proxy_url: str | None = None
    groq_tls_version: str = "1.2"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="ignore",
    )


settings = Settings()


