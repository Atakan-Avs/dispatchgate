from re import fullmatch
from typing import Self

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="DISPATCHGATE_",
        env_file=".env",
        env_file_encoding="utf-8",
        hide_input_in_errors=True,
        dotenv_filtering="only_existing",
    )

    db_host: str = Field(min_length=1)
    db_port: int = Field(ge=1, le=65535)
    db_name: str = Field(min_length=1)
    db_user: str = Field(min_length=1)
    db_password: SecretStr = Field(min_length=1)

    @property
    def database_url(self) -> URL:
        return URL.create(
            "postgresql+psycopg",
            username=self.db_user,
            password=self.db_password.get_secret_value(),
            host=self.db_host,
            port=self.db_port,
            database=self.db_name,
        )


class ApiKeySettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="DISPATCHGATE_",
        env_file=".env",
        env_file_encoding="utf-8",
        hide_input_in_errors=True,
        dotenv_filtering="only_existing",
    )

    collection_api_key: SecretStr = Field(min_length=32)
    management_api_key: SecretStr = Field(min_length=32)

    @field_validator("collection_api_key", "management_api_key")
    @classmethod
    def validate_api_key(cls, value: SecretStr) -> SecretStr:
        if fullmatch(r"[A-Za-z0-9_-]+", value.get_secret_value()) is None:
            raise ValueError("API keys must contain URL-safe ASCII characters")

        return value

    @model_validator(mode="after")
    def validate_distinct_keys(self) -> Self:
        if self.collection_api_key == self.management_api_key:
            raise ValueError("Collection and management API keys must differ")

        return self


class RateLimitSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="DISPATCHGATE_",
        env_file=".env",
        env_file_encoding="utf-8",
        hide_input_in_errors=True,
        dotenv_filtering="only_existing",
    )

    rate_limit_requests: int = Field(default=100, ge=1)
    rate_limit_window_seconds: int = Field(default=60, ge=1)
    redis_host: str = Field(default="127.0.0.1", min_length=1)
    redis_port: int = Field(default=6379, ge=1, le=65535)


class WebhookSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="DISPATCHGATE_",
        env_file=".env",
        env_file_encoding="utf-8",
        hide_input_in_errors=True,
        dotenv_filtering="only_existing",
    )

    webhook_signing_secret: SecretStr | None = Field(default=None, min_length=32)
