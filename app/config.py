"""Environment-based application settings."""

from functools import lru_cache
from pathlib import Path
from typing import Optional

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Load configuration from environment variables and optional `.env` file."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # OpenAI
    openai_api_key: str = Field(..., description="OpenAI API key")
    openai_model: str = Field(default="gpt-4o-mini", description="Chat model for analysis")
    openai_timeout_seconds: float = Field(default=120.0, ge=10.0, le=600.0)
    openai_max_diff_chars_per_commit: int = Field(
        default=12_000,
        ge=500,
        le=100_000,
        description="Truncate combined diff text per commit for the model context",
    )

    # Git repository
    git_repo_path: Path = Field(
        default_factory=lambda: Path.cwd(),
        description="Path to the git repository to analyze",
    )
    git_author_email: Optional[str] = Field(
        default=None,
        description="If set, only commits by this author email; else current git user.email",
    )
    git_binary: str = Field(default="git", description="Git executable name")

    # Analysis parameters
    lookback_days: int = Field(default=7, ge=1, le=365)
    session_gap_minutes: int = Field(default=90, ge=1, le=24 * 60)
    min_session_minutes: int = Field(
        default=12,
        ge=1,
        le=240,
        description="Floor for a single-commit session when diff is tiny",
    )
    max_session_minutes: int = Field(
        default=8 * 60,
        ge=30,
        le=24 * 60,
        description="Cap a session span to avoid overnight clock errors",
    )
    complexity_scale: float = Field(
        default=0.35,
        ge=0.0,
        le=2.0,
        description="Multiplier strength for complexity-based hour adjustment",
    )

    @field_validator("git_repo_path", mode="before")
    @classmethod
    def _coerce_path(cls, v: str | Path) -> Path:
        return Path(v).resolve() if v is not None else Path.cwd()


@lru_cache
def get_settings() -> Settings:
    """Cached settings singleton for FastAPI dependency injection."""
    return Settings()
