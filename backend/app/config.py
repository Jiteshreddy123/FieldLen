"""Application configuration loaded from environment variables."""

from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Runtime settings for FieldLens backend."""

    app_name: str = "FieldLens API"
    app_env: str = "development"
    data_backend: str = "local"  # "local" or "aws"
    cors_origins: str = "http://localhost:3000"

    # AWS settings (Milestone 2+)
    aws_profile: str | None = None
    aws_region: str = "us-east-1"
    s3_bucket_name: str = ""
    dynamodb_table_name: str = "fieldlens-records"

    # LLM configuration (Milestone 3)
    llm_provider: str = "mock"  # "gemini" | "bedrock" | "mock"
    bedrock_model_id: str = "anthropic.claude-3-5-sonnet-20241022-v2:0"
    llm_api_key: str = ""
    llm_model_id: str = "gemini-2.5-flash"

    model_config = SettingsConfigDict(
        env_file=(str(REPO_ROOT / ".env"), str(BACKEND_DIR / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


def get_settings() -> Settings:
    """Return fresh settings instance so .env edits take effect immediately."""
    return Settings()
