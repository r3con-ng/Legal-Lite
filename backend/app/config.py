from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: Literal["development", "test", "production"] = "development"
    database_url: str = "sqlite:///./storage/legal-lite.db"
    upload_dir: Path = Path("./storage/uploads")
    max_upload_mb: int = Field(20, ge=1, le=50)
    max_document_pages: int = Field(100, ge=1, le=200)
    max_extracted_chars: int = Field(200_000, ge=1000, le=500_000)
    frontend_origin: str = "http://localhost:3000,http://127.0.0.1:3000"
    secure_cookies: bool = False
    session_hours: int = Field(24, ge=1, le=168)
    report_hours: int = Field(24, ge=1, le=168)
    job_slots: int = Field(3, ge=1, le=12)

    ocr_provider: Literal["auto", "tesseract", "paddle", "off"] = "auto"
    tesseract_languages: str = "eng+hin"
    ocr_timeout_seconds: int = Field(18, ge=1, le=90)
    extraction_budget_seconds: int = Field(150, ge=10, le=600)

    ollama_enabled: bool = True
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "qwen2.5:7b-instruct"
    ollama_timeout_seconds: int = Field(35, ge=1, le=180)
    model_budget_seconds: int = Field(200, ge=5, le=1800)
    model_max_clauses: int = Field(24, ge=1, le=100)
    ollama_embedding_model: str = "bge-m3"
    vector_retrieval_enabled: bool = True

    cloud_inference_enabled: bool = False
    cloud_provider_api_key: SecretStr = SecretStr("")
    cloud_model: str = "gpt-4.1-mini"
    report_font_dir: Path | None = Path(__file__).resolve().parent / "data" / "fonts"

    @field_validator("database_url", mode="before")
    @classmethod
    def use_psycopg_driver(cls, value: str) -> str:
        if value.startswith("postgres://"):
            return "postgresql+psycopg://" + value.removeprefix("postgres://")
        if value.startswith("postgresql://"):
            return "postgresql+psycopg://" + value.removeprefix("postgresql://")
        return value

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    @property
    def cors_origins(self) -> list[str]:
        return [value.strip().rstrip("/") for value in self.frontend_origin.split(",") if value.strip()]

    @property
    def cloud_available(self) -> bool:
        return self.cloud_inference_enabled and bool(self.cloud_provider_api_key.get_secret_value())

    @model_validator(mode="after")
    def validate_production(self):
        if any(not value.startswith(("http://", "https://")) or "*" in value for value in self.cors_origins):
            raise ValueError("FRONTEND_ORIGIN must list explicit HTTP(S) origins")
        if self.app_env == "production":
            if not self.secure_cookies or not self.cors_origins or any(
                not value.startswith("https://") for value in self.cors_origins
            ):
                raise ValueError("Production requires secure cookies and explicit HTTPS origins")
            if not self.database_url.startswith("postgresql+psycopg://"):
                raise ValueError("Production requires PostgreSQL via psycopg")
        return self
