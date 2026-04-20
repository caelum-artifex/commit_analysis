from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    openai_api_key: str = Field(
        default="",
        description="OpenAI API key (required for analyze/chat endpoints)",
    )
    openai_vision_model: str = Field(
        default="gpt-4o-mini",
        description="Model with vision for food image analysis",
    )
    openai_chat_model: str = Field(
        default="gpt-4o-mini",
        description="Model for conversational responses",
    )
    max_image_bytes: int = Field(
        default=15 * 1024 * 1024,
        ge=1_000_000,
        le=25 * 1024 * 1024,
        description="Maximum uploaded image size in bytes",
    )
    allowed_image_content_types: frozenset[str] = frozenset(
        {"image/jpeg", "image/png", "image/webp", "image/gif"}
    )
    request_timeout_seconds: float = Field(default=120.0, ge=10.0, le=300.0)


@lru_cache
def get_settings() -> Settings:
    return Settings()
